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
LAPSE_LETTER_DAYS = (1, 7, 21)  # build plan section 14: letters before any lapse (read from the ledger)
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
    version = "1.2.0"
    owner = "SMF4 Chief Risk Officer / SMF16 Compliance Oversight"
    model_capable = True

    def run(self, case, ctx: AgentContext):
        if ctx.inputs.get("task") == "check_lapse":
            return self._check_lapse(ctx.inputs)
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

    def _check_lapse(self, inp):
        """Section 14: the second line confirms each lapse from the ledger, not from the Credit Control Agent's
        own account of the case."""
        out = check_lapse_from_ledger(inp["entries"], inp["policy_id"], inp["arrears_case"])
        reasons = ["LAPSE_CHECK_AGREES"] if out["agrees"] else ["LAPSE_CHECK_DISAGREES"] + [
            "PROBLEM_" + p.split(":")[0].upper().replace(" ", "_").replace("'", "") for p in out["problems"]]
        return self.result(out, reasons)


def check_lapse_from_ledger(entries: list[dict], policy_id: str, case_id: str) -> dict:
    """The second line's own reading of the record: what was sent and offered on this arrears case, and whether a
    sign of difficulty is open without the Customer care lead's signature. It reads only the ledger."""
    mine = [e for e in entries if e["case_id"] == policy_id and e["payload"].get("arrears_case") == case_id]
    days = {e["payload"]["day"] for e in mine if e["event"] == "credit.letter"}
    offered = any(e["event"] == "credit.letter" and e["payload"].get("letter") in ("CC_DAY7_SUPPORT", "CC_NO_WRITE_OFF")
                  for e in mine)
    flags = {f for e in mine if e["event"] == "credit.flag" for f in e["payload"]["flags"]}
    agreed = any(e["event"] == "credit.support" and e["payload"].get("granted") is True for e in mine)
    signed = any(e["event"] == "human.review" and e["payload"].get("gate") == "lapse_flagged_customer"
                 and e["payload"].get("approve") for e in entries if e["case_id"] == policy_id
                 and e["payload"].get("arrears_case", case_id) == case_id)
    problems = []
    if not set(LAPSE_LETTER_DAYS) <= days:
        problems.append("letters missing: " + ", ".join(f"day {d}" for d in LAPSE_LETTER_DAYS if d not in days))
    if not offered:
        problems.append("support not offered")
    if agreed:
        problems.append("support was agreed")
    if flags and not signed:
        problems.append("sign of difficulty open without the Customer care lead's signature")
    return {"case": case_id, "agrees": not problems, "problems": problems, "letters": sorted(days),
            "flags": sorted(flags)}


