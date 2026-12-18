"""Internal Audit Agent (third line of defence).

Each month, independently samples decisions from the ledger and re-performs
them: new-business cases are replayed in a fresh company from their original
inputs, and every sampled ledger entry is checked for a named owner, a version
and reasons. Findings go to the audit committee (the Head of Internal Audit).

Runs on the checking vendor. Rule-based findings always stand; a model can add
an assessment, never remove a finding.
"""

from __future__ import annotations

import json

from .base import Agent, AgentContext

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["assessment", "extra_findings"],
          "properties": {"assessment": {"type": "string"},
                         "extra_findings": {"type": "array", "items": {"type": "string"}}}}
SYSTEM = (
    "You are the internal audit agent of a simulated UK life insurer, independent of the agents you audit. "
    "Given the results of this month's re-performance sample, write a short assessment for the audit "
    "committee and list any further findings. Answer only with the JSON object requested."
)


class InternalAuditAgent(Agent):
    name = "internal_audit"
    version = "1.0.0"
    owner = "SMF5 Head of Internal Audit"
    model_capable = True

    def run(self, case, ctx: AgentContext):
        sample = ctx.inputs["sample"]  # [{case_id, replay_match, differences}]
        entries = ctx.inputs["entries_checked"]  # [{seq, actor, has_owner, has_version, has_reasons}]
        findings = []
        for s in sample:
            if not s["replay_match"]:
                findings.append(f"Case {s['case_id']}: replay gave a different decision")
        for e in entries:
            missing = [k for k in ("has_owner", "has_version", "has_reasons") if not e[k]]
            if missing:
                findings.append(f"Ledger entry {e['seq']} ({e['actor']}): missing {', '.join(m[4:] for m in missing)}")
        prompt = json.dumps({"sample": sample, "entries_checked": len(entries), "findings": findings},
                            sort_keys=True)
        out, model, reasons = self.ask_model(ctx, "audit_assessment", SYSTEM, prompt, SCHEMA)
        assessment = (out or {}).get("assessment") or (
            "No exceptions found in the sample." if not findings else f"{len(findings)} exception(s) found.")
        if out:
            findings += [f"(model) {f}" for f in out["extra_findings"]]
        result = {"month": ctx.inputs.get("month"), "cases_replayed": len(sample),
                  "entries_checked": len(entries), "findings": findings, "assessment": assessment}
        reasons += [f"REPLAYED_{len(sample)}", f"FINDINGS_{len(findings)}"]
        return self.result(result, reasons, model=model)
