"""Regulatory Reporting Agent: drafts quarterly returns for the CFO to sign.

Light simulation drafts three returns as JSON with internal consistency
checks: a solvency summary, a complaints return (FCA DISP style counts), and a
claims summary. Nothing is filed anywhere; the Chief Finance Officer must sign
every return. The full simulation maps these to the Bank of England insurance
reporting taxonomy and adds a "regulator" that reviews them.
"""

from __future__ import annotations

from .base import Agent, AgentContext


class RegulatoryReportingAgent(Agent):
    name = "regulatory_reporting"
    version = "2.1.0"
    owner = "SMF2 Chief Finance Officer"

    def run(self, case, ctx: AgentContext):
        q = ctx.inputs["quarter"]
        act = ctx.inputs["actuarial"]
        comp = ctx.inputs["complaints"]
        claims = ctx.inputs["claims"]
        checks = []
        if abs(act["assets_gbp"] - act["reserves_net_gbp"] - act.get("risk_margin_gbp", 0)
               - act.get("other_liabilities_gbp", 0) - act["own_funds_gbp"]) > 1:
            checks.append("BALANCE_SHEET_DOES_NOT_ADD_UP")
        if act["scr_gbp"] and abs(act["own_funds_gbp"] / act["scr_gbp"] - act["solvency_ratio"]) > 0.01:
            checks.append("SOLVENCY_RATIO_INCONSISTENT")
        if comp["closed"] > comp["opened"] + comp.get("open_at_start", 0):
            checks.append("MORE_COMPLAINTS_CLOSED_THAN_EXIST")
        returns = {
            "solvency_summary": {k: act.get(k) for k in ("assets_gbp", "reserves_net_gbp", "risk_margin_gbp",
                                                         "other_liabilities_gbp", "own_funds_gbp", "scr_gbp", "scr_components_gbp",
                                                         "solvency_ratio")},
            "complaints_return": comp,
            "claims_summary": claims,
        }
        out = {"quarter": q, "returns": returns, "validation_failures": checks, "status": "draft_for_sign_off"}
        reasons = ["DRAFTED_3_RETURNS"] + (checks or ["VALIDATION_PASSED"])
        return self.result(out, reasons, needs_human="regulatory_return")
