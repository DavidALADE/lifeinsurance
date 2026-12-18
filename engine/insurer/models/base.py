"""Provider interface, the no-model provider, and record/replay."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


class ModelUnavailable(RuntimeError):
    """The provider cannot answer (no model configured, no recording, network error)."""


@dataclass(frozen=True)
class ModelRequest:
    agent: str
    task: str  # short task name, e.g. "triage_contact"
    system: str
    prompt: str
    schema: dict[str, Any]  # JSON schema the answer must match
    max_tokens: int = 2000


@dataclass(frozen=True)
class ModelResponse:
    output: dict[str, Any]
    provider: str
    vendor: str
    model: str
    request_hash: str
    usage: dict[str, int] = field(default_factory=dict)


def request_hash(req: ModelRequest) -> str:
    raw = json.dumps(asdict(req), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


class Provider:
    name: str = "base"
    vendor: str = "none"
    model: str = "none"

    def complete(self, req: ModelRequest) -> ModelResponse:  # pragma: no cover - interface
        raise NotImplementedError

    @property
    def uses_model(self) -> bool:
        return True

    def describe(self) -> dict[str, str]:
        return {"provider": self.name, "vendor": self.vendor, "model": self.model}


class RulesProvider(Provider):
    """No model. Agents fall back to their rule-based logic."""

    name, vendor, model = "rules", "none", "none"

    @property
    def uses_model(self) -> bool:
        return False

    def complete(self, req: ModelRequest) -> ModelResponse:
        raise ModelUnavailable("rules provider has no model")


class ReplayProvider(Provider):
    """Serves answers recorded earlier by RecordingProvider, keyed by request hash.

    The cassette records the vendor and model that produced each answer, so a
    replayed run reports the same model ids as the original.
    """

    name = "replay"

    def __init__(self, cassette: str | Path):
        self.path = Path(cassette)
        self._calls: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self._calls[rec["request_hash"]] = rec
        vendors = {r["vendor"] for r in self._calls.values()}
        models = {r["model"] for r in self._calls.values()}
        self.vendor = ",".join(sorted(vendors)) or "recorded"
        self.model = ",".join(sorted(models)) or "recorded"

    def complete(self, req: ModelRequest) -> ModelResponse:
        h = request_hash(req)
        rec = self._calls.get(h)
        if rec is None:
            raise ModelUnavailable(f"no recording for request {h} ({req.agent}/{req.task})")
        return ModelResponse(rec["output"], "replay", rec["vendor"], rec["model"], h, rec.get("usage", {}))


class RecordingProvider(Provider):
    """Wraps a live provider and appends every answer to a cassette file."""

    def __init__(self, inner: Provider, cassette: str | Path):
        self.inner = inner
        self.path = Path(cassette)
        self.name, self.vendor, self.model = inner.name, inner.vendor, inner.model
        self._lock = threading.Lock()

    @property
    def uses_model(self) -> bool:
        return self.inner.uses_model

    def complete(self, req: ModelRequest) -> ModelResponse:
        res = self.inner.complete(req)
        rec = {"request_hash": res.request_hash, "agent": req.agent, "task": req.task,
               "vendor": res.vendor, "model": res.model, "output": res.output, "usage": res.usage}
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")
        return res
