"""Risk and Compliance Agent (second line of defence).

Watches the first-line agents against risk appetite and conduct rules every
month: solvency against appetite, complaint deadlines, human sign-offs left
waiting, and whether outcomes differ across customer groups (Consumer Duty
outcome monitoring and Equality Act awareness).

It runs on the checking vendor (see insurer/models/config.py). Its rule-based
alerts always stand; a model can add alerts and a summary, never remove one.
A gap between groups is a prompt to investigate, not proof of unfairness:
health differs between groups, and the published manual explains most gaps.
"""

from __future__ import annotations

import json

from ..limits import LIMITS
from .base import Agent, AgentContext

MIN_GROUP = 30
GAP_RATIO = 2.0
GAP_ABS = 0.05

ALERT = {"type": "object", "additionalProperties": False, "required": ["severity", "area", "finding"],
         "properties": {"severity": {"type": "string", "enum": ["low", "medium", "high"]},
                        "area": {"type": "string"}, "finding": {"type": "string"}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["alerts", "summary"],
          "properties": {"alerts": {"type": "array", "items": ALERT}, "summary": {"type": "string"}}}
SYSTEM = (
    "You are the risk and compliance monitoring agent of a simulated UK life insurer. You check the work "
    "of other AI agents. Review the month's metrics for breaches of risk appetite, FCA Consumer Duty "
    "concerns, complaint handling problems and unexplained outcome gaps between customer groups. "
    "Be specific and cite the metric. Do not repeat alerts already raised by the rules. Answer only "
    "with the JSON object requested."
)


def rule_alerts(m: dict) -> list[dict]:
    alerts = []
    r = m.get("solvency_ratio")
    if r is not None and r < LIMITS.min_solvency_ratio:
        alerts.append({"severity": "high", "area": "solvency",
                       "finding": f"Solvency ratio {r:.0%} is below the {LIMITS.min_solvency_ratio:.0%} appetite"})
    exp = m.get("mortality_experience") or {}
    if exp.get("expected_deaths", 0) >= 5 and (exp.get("actual_to_expected") or 0) > 1.2:
        alerts.append({"severity": "high", "area": "pricing_basis",
                       "finding": f"{exp['actual_deaths']} deaths against {exp['expected_deaths']} expected by the "
                                  f"pricing basis (A/E {exp['actual_to_expected']:.0%}); the Chief Actuary should "
                                  "review the basis"})
    if m.get("complaints_overdue", 0):
        alerts.append({"severity": "high", "area": "complaints",
                       "finding": f"{m['complaints_overdue']} complaint(s) past the 8-week deadline"})
    old = [p for p in m.get("pending_reviews", []) if p["days_waiting"] > 14]
    if old:
        alerts.append({"severity": "medium", "area": "human_oversight",
                       "finding": f"{len(old)} sign-off(s) waiting more than 14 days"})
    for dim, groups in m.get("fairness", {}).items():
        big = {g: v for g, v in groups.items() if v["n"] >= MIN_GROUP}
        if len(big) < 2:
            continue
        lo_g = min(big, key=lambda g: big[g]["adverse_rate"])
        hi_g = max(big, key=lambda g: big[g]["adverse_rate"])
        lo, hi = big[lo_g]["adverse_rate"], big[hi_g]["adverse_rate"]
        if hi - lo > GAP_ABS and (lo == 0 or hi / lo > GAP_RATIO):
            alerts.append({"severity": "medium", "area": f"fairness:{dim}",
                           "finding": f"Adverse underwriting outcomes {hi:.0%} for {dim}={hi_g} vs "
                                      f"{lo:.0%} for {dim}={lo_g}; investigate whether the manual explains it"})
    return alerts


class RiskComplianceAgent(Agent):
    name = "risk_compliance"
    version = "1.1.0"
    owner = "SMF4 Chief Risk Officer / SMF16 Compliance Oversight"
    model_capable = True

    def run(self, case, ctx: AgentContext):
        m = ctx.inputs["metrics"]
        alerts = [{**a, "source": "rules"} for a in rule_alerts(m)]
        prompt = (f"Metrics (JSON):\n{json.dumps(m, sort_keys=True)}\n\n"
                  f"Alerts already raised by the rules (JSON):\n{json.dumps(alerts, sort_keys=True)}")
        out, model, reasons = self.ask_model(ctx, "monthly_review", SYSTEM, prompt, SCHEMA)
        summary = f"{len(alerts)} rule-based alert(s)."
        if out is not None:
            alerts += [{**a, "source": "model"} for a in out["alerts"]]
            summary = out["summary"]
        reasons += [f"ALERT_{a['severity'].upper()}_{a['area'].upper().replace(':', '_')}" for a in alerts] \
            or ["NO_ALERTS"]
        return self.result({"month": m.get("month"), "alerts": alerts, "summary": summary}, reasons, model=model)
