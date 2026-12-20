"""A simulated supervisor that reviews every filed return.

It works only from what a real supervisor would have: the filed return and,
because this company publishes it, the hash-chained ledger. For each filing it
re-performs a set of checks and writes its findings to the ledger as an
external actor. It is a test harness, not a model of how the PRA or FCA work.

Checks:
    balance sheet adds up (assets = reserves + risk margin + other liabilities + own funds)
    own funds cover the capital requirement (solvency ratio at least 100%)
    claims paid in the return match the claim settlements in the ledger
    complaints opened in the return match the complaints logged in the ledger
    filed within 6 weeks of quarter end
    ledger hash chain verifies
"""

from __future__ import annotations

from datetime import date
from typing import Any

FILING_DEADLINE_DAYS = 42


def quarter_end(q: str) -> date:
    year, n = int(q[1:5]), int(q[-1])
    month = n * 3
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1)


def review(filing: dict[str, Any], ledger) -> dict[str, Any]:
    entries = list(ledger)
    upto = next((i for i, e in enumerate(entries) if e["hash"] == filing["ledger_head"]), len(entries) - 1)
    seen = entries[: upto + 1]
    r = filing["returns"]
    s = r["solvency_summary"]
    findings = []
    if abs(s["assets_gbp"] - s["reserves_net_gbp"] - (s.get("risk_margin_gbp") or 0)
           - (s.get("other_liabilities_gbp") or 0) - s["own_funds_gbp"]) > 1:
        findings.append({"severity": "high", "check": "balance_sheet", "detail": "assets do not equal liabilities plus own funds"})
    if s["solvency_ratio"] is not None and s["solvency_ratio"] < 1.0:
        findings.append({"severity": "high", "check": "scr_coverage",
                         "detail": f"solvency ratio {s['solvency_ratio']:.0%} is below 100%: SCR breach"})
    paid = round(sum(e["payload"]["paid_gbp"] for e in seen if e["event"] == "claim.settled"), 2)
    if abs(paid - r["claims_summary"]["paid_gbp"]) > 1:
        findings.append({"severity": "medium", "check": "claims_reconciliation",
                         "detail": f"return says £{r['claims_summary']['paid_gbp']:,.2f} paid, ledger shows £{paid:,.2f}"})
    complaints = sum(1 for e in seen if e["event"] == "agent.decision" and e["actor"] == "customer_service"
                     and e["payload"]["output"].get("intent") == "complaint")
    if complaints != r["complaints_return"]["opened"]:
        findings.append({"severity": "medium", "check": "complaints_reconciliation",
                         "detail": f"return says {r['complaints_return']['opened']} opened, ledger shows {complaints}"})
    late = (date.fromisoformat(filing["filed"]) - quarter_end(filing["quarter"])).days
    if late > FILING_DEADLINE_DAYS:
        findings.append({"severity": "medium", "check": "timeliness", "detail": f"filed {late} days after quarter end"})
    if not ledger.verify().ok:
        findings.append({"severity": "high", "check": "ledger_integrity", "detail": "ledger hash chain does not verify"})
    accepted = not any(f["severity"] == "high" for f in findings)
    return {"quarter": filing["quarter"], "accepted": accepted, "findings": findings}


def review_new_filings(company) -> list[dict[str, Any]]:
    out = []
    done = {e["payload"]["quarter"] for e in company.ledger if e["event"] == "regulator.review"}
    for f in company.filings:
        if f["quarter"] in done:
            continue
        res = review(f, company.ledger)
        company.ledger.append(case_id=f["quarter"], actor="simulated_regulator", actor_type="external",
                              event="regulator.review", payload=res)
        out.append(res)
    return out
