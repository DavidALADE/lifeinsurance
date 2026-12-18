"""Common interface for every agent.

Every agent has a published rule-based implementation. Agents marked
`model_capable` can also ask an AI model through a pluggable Provider
(`insurer.models`). If no model is configured, or the model's answer is
unavailable or fails validation, the agent falls back to its rules and says so
in its reasons. Either way the same tests and the public sandbox keep working.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

from ..models.base import ModelRequest, ModelUnavailable, Provider, RulesProvider
from ..schema import AgentResult, Case

if TYPE_CHECKING:
    from ..vault import HealthVault


@dataclass
class AgentContext:
    """What the Orchestrator hands an agent for one run."""

    vault: "HealthVault"
    today: str  # ISO date, injected so runs are reproducible
    inputs: dict[str, Any]  # extra inputs for this step, e.g. the health declaration
    provider: Provider = field(default_factory=RulesProvider)

    def read_health(self, agent: str, case: Case, purpose: str):
        if case.health_ref is None:
            raise ValueError("case has no health record")
        return self.vault.get(agent, case.case_id, case.health_ref, purpose)


def check_schema(value: Any, schema: dict[str, Any]) -> str | None:
    """Small JSON-schema subset check (object, array, string, integer, number,
    boolean, enum, required). Returns an error message or None."""
    t = schema.get("type")
    if "enum" in schema and value not in schema["enum"]:
        return f"{value!r} not in {schema['enum']}"
    if t == "object":
        if not isinstance(value, dict):
            return "expected object"
        for k in schema.get("required", []):
            if k not in value:
                return f"missing {k}"
        for k, sub in schema.get("properties", {}).items():
            if k in value and (err := check_schema(value[k], sub)):
                return f"{k}: {err}"
    elif t == "array":
        if not isinstance(value, list):
            return "expected array"
        for i, item in enumerate(value):
            if err := check_schema(item, schema.get("items", {})):
                return f"[{i}]: {err}"
    elif t == "string" and not isinstance(value, str):
        return "expected string"
    elif t == "boolean" and not isinstance(value, bool):
        return "expected boolean"
    elif t == "integer" and (not isinstance(value, int) or isinstance(value, bool)):
        return "expected integer"
    elif t == "number" and (not isinstance(value, (int, float)) or isinstance(value, bool)):
        return "expected number"
    return None


class Agent(ABC):
    name: str
    version: str
    owner: str  # accountable Senior Manager Function
    implementation: str = "rules"
    model_capable: bool = False

    @abstractmethod
    def run(self, case: Case | None, ctx: AgentContext) -> AgentResult: ...

    def result(self, output: dict[str, Any], reasons=(), needs_human: str | None = None,
               model: dict[str, Any] | None = None) -> AgentResult:
        return AgentResult(self.name, self.version, output, tuple(reasons), needs_human, model)

    def ask_model(self, ctx: AgentContext, task: str, system: str, prompt: str, schema: dict[str, Any],
                  check: Callable[[dict[str, Any]], str | None] | None = None):
        """Ask the configured model. Returns (output, model_info, reasons).

        output is None when the agent should use its rules instead; reasons
        then say why (no model configured, model unavailable, invalid answer)."""
        if not ctx.provider.uses_model:
            return None, None, []
        req = ModelRequest(agent=self.name, task=task, system=system, prompt=prompt, schema=schema)
        try:
            res = ctx.provider.complete(req)
        except ModelUnavailable as e:
            return None, {**ctx.provider.describe(), "error": str(e)[:200]}, ["MODEL_UNAVAILABLE_USED_RULES"]
        info = {"provider": res.provider, "vendor": res.vendor, "model": res.model,
                "request_hash": res.request_hash}
        err = check_schema(res.output, schema) or (check(res.output) if check else None)
        if err:
            return None, {**info, "error": f"invalid answer: {err}"[:200]}, ["MODEL_OUTPUT_INVALID_USED_RULES"]
        return res.output, info, ["MODEL_ANSWER"]
