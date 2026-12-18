"""Which provider serves which agent, and the independence rule.

The blueprint (decided 18 Dec 2026) puts the checking agents (risk and
compliance, internal audit) on a different AI vendor from the agents they
check, so one vendor's blind spots are not marked by the same vendor. This
module enforces that at start-up: a config where both lines share a vendor
is refused.

Config file (TOML), e.g. `models.toml`:

    [first_line]                    # agents that do the work
    provider = "anthropic"
    model = "claude-opus-5-5"

    [second_line]                   # agents that check the work
    provider = "openai_compatible"
    vendor = "open-weights"         # free text, used for the independence check
    model = "<pinned model id>"
    base_url = "http://localhost:11434/v1"
    api_key_env = ""                # name of the env var holding the key, if any

    [overrides]                     # optional per-agent override
    customer_service = { provider = "rules" }

    [recording]
    cassette = "runs/cassette.jsonl"  # record live answers for later replay
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .base import Provider, RecordingProvider, ReplayProvider, RulesProvider

SECOND_LINE = frozenset({"risk_compliance", "internal_audit"})


class IndependenceError(ValueError):
    pass


def line_of_defence(agent: str) -> str:
    return "second_line" if agent in SECOND_LINE else "first_line"


def build_provider(spec: dict[str, Any]) -> Provider:
    kind = spec.get("provider", "rules")
    if kind == "rules":
        return RulesProvider()
    if kind == "replay":
        return ReplayProvider(spec["cassette"])
    if kind == "anthropic":
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(model=spec.get("model", "claude-opus-5-5"), effort=spec.get("effort", "medium"))
    if kind == "openai_compatible":
        from .openai_compatible import OpenAICompatibleProvider
        return OpenAICompatibleProvider(base_url=spec["base_url"], model=spec["model"],
                                        vendor=spec.get("vendor", "unspecified"),
                                        api_key_env=spec.get("api_key_env", ""))
    raise ValueError(f"unknown provider {kind!r}")


@dataclass
class ModelConfig:
    first_line: dict[str, Any] = field(default_factory=lambda: {"provider": "rules"})
    second_line: dict[str, Any] = field(default_factory=lambda: {"provider": "rules"})
    overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    cassette: str | None = None
    _cache: dict[str, Provider] = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, path: str | Path | None) -> "ModelConfig":
        if not path:
            return cls()
        data = tomllib.loads(Path(path).read_text())
        cfg = cls(first_line=data.get("first_line", {"provider": "rules"}),
                  second_line=data.get("second_line", {"provider": "rules"}),
                  overrides=data.get("overrides", {}),
                  cassette=(data.get("recording") or {}).get("cassette"))
        cfg.check_independence()
        return cfg

    @classmethod
    def replay(cls, cassette: str | Path) -> "ModelConfig":
        spec = {"provider": "replay", "cassette": str(cassette)}
        return cls(first_line=spec, second_line=spec)

    def spec_for(self, agent: str) -> dict[str, Any]:
        return self.overrides.get(agent) or getattr(self, line_of_defence(agent))

    def provider_for(self, agent: str) -> Provider:
        from ..agents import AGENTS
        if agent in AGENTS and not AGENTS[agent].model_capable:
            return RulesProvider()  # this agent has no model step yet
        key = repr(sorted(self.spec_for(agent).items()))
        if key not in self._cache:
            p = build_provider(self.spec_for(agent))
            if self.cassette and p.uses_model and not isinstance(p, ReplayProvider):
                p = RecordingProvider(p, self.cassette)
            self._cache[key] = p
        return self._cache[key]

    def check_independence(self) -> None:
        def vendor(spec):
            if spec.get("provider", "rules") in ("rules", "replay"):
                return None
            return spec.get("vendor") or spec["provider"]

        first = {vendor(self.spec_for(a)) for a in _first_line_agents()} - {None}
        second = {vendor(self.spec_for(a)) for a in SECOND_LINE} - {None}
        shared = first & second
        if shared:
            raise IndependenceError(
                f"checking agents must use a different AI vendor from the agents they check; "
                f"both lines use {sorted(shared)}")

    def describe(self) -> dict[str, Any]:
        from ..agents import AGENTS
        out = {}
        for name in AGENTS:
            spec = self.spec_for(name)
            kind = spec.get("provider", "rules")
            if not AGENTS[name].model_capable:
                spec, kind = {}, "rules"
            out[name] = {"line": "third_line" if name == "internal_audit" else line_of_defence(name),
                         "provider": kind,
                         "vendor": {"rules": "none", "replay": "recorded"}.get(kind, spec.get("vendor", kind)),
                         "model": spec.get("model", "none" if kind == "rules" else spec.get("cassette", ""))}
        return out


def _first_line_agents():
    from ..agents import AGENTS
    return [a for a in AGENTS if a not in SECOND_LINE]
