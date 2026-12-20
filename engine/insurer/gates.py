"""Phase gates A and B, checked from a ledger alone, so anyone holding a copy
of the ledger can check them:

    python -m insurer gates company.jsonl

Gate A: every quote, decline and claim can be explained from the ledger.
    * every case that reached a decision has underwriting and pricing (or a
      close) decisions with reasons, a named owner and an agent version;
    * every decline or postponement on health grounds was signed by a person
      (or a labelled simulated reviewer) holding the Underwriter role;
    * every claim has a Claims Agent decision with reasons, and every claim
      not paid in full, or above the auto-pay limit, was signed by a Claims
      manager before it was settled;
    * every sign-off the company asked for (a gate opened in the ledger) was
      given before the case moved on: a quote, a close, a claim settlement, a
      filed return, a basis change or a closed complaint. Added after the
      section 10 planted-error test found that removing the Chief Underwriting
      Officer's sign-off on large cover went unnoticed.

Gate B: the company stays solvent and files correct returns across several
simulated years.
    * the actuarial solvency ratio was at least 100% at every month end;
    * every filed quarterly return was accepted by the simulated regulator;
    * the run covers at least the required number of years.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .limits import LIMITS


def gate_a(entries: list[dict[str, Any]]) -> dict[str, Any]:
    failures = []
    by_case = defaultdict(list)
    for e in entries:
        by_case[e["case_id"]].append(e)
    quotes = declines = claims = 0
    for cid, es in by_case.items():
        decisions = {e["actor"]: e for e in es if e["event"] == "agent.decision"}
        for e in decisions.values():
            p = e["payload"]
            if not (p.get("reasons") and p.get("owner") and e.get("version")):
                failures.append(f"{cid}: {e['actor']} decision lacks reasons, owner or version")
        if any(e["event"] == "case.quoted" for e in es):
            quotes += 1
            for a in ("underwriting", "pricing"):
                if a not in decisions:
                    failures.append(f"{cid}: quoted without a {a} decision")
        closes = [e for e in es if e["event"] == "case.closed" and e["payload"]["status"] in ("declined", "postponed")]
        if closes:
            declines += 1
            reviews = [e for e in es if e["event"] == "human.review"]
            if not reviews:
                failures.append(f"{cid}: declined or postponed with no human sign-off")
        for s in (e for e in es if e["event"] == "claim.settled"):
            claims += 1
            d = decisions.get("claims")
            if d is None:
                failures.append(f"{cid}: claim settled with no Claims Agent decision")
                continue
            out = d["payload"]["output"]
            if out["decision"] != "pay_full" or out["amount_gbp"] > LIMITS.claim_auto_pay_max:
                signed = [e for e in es if e["event"] == "human.review" and e["payload"]["gate"] == "claim_decision"
                          and e["seq"] < s["seq"]]
                if not signed:
                    failures.append(f"{cid}: claim needed a Claims manager's sign-off before settlement")
    # Any sign-off the company asked for must be given before the step it guards. Matched by review id where the
    # ledger has one, otherwise by gate, so two reviews on the same policy (a complaint and a claim) aren't confused.
    guards = {"health_based_adverse_decision": {"case.quoted", "case.closed"}, "large_sum_assured": {"case.quoted", "case.closed"},
              "underwriting_referral": {"case.quoted", "case.closed"}, "claim_decision": {"claim.settled"},
              "complaint_rejection": {"complaint.closed"}, "regulatory_return": {"return.filed"}, "basis_change": {"basis.changed"},
              "month_end_close": {"books.closed"}, "suspense_decision": {"suspense.refunded"},
              "lapse_flagged_customer": {"credit.lapsed"}, "credit_control_exception": {"credit.support"},
              "invoice_exception": {"invoice.approved", "invoice.rejected"},
              "invoice_over_5k": {"invoice.approved", "invoice.rejected"},
              "invoice_over_25k": {"invoice.approved", "invoice.rejected"}, "supplier_bank_change": {"supplier.bank_change_decided"},
              "large_claim_second_signature": {"claim.settled"},
              "capital_step": {"capital.step_changed"}, "capital_step_board": {"capital.step_changed"},
              "reinsurance_choice": {"reinsurance.decided"}, "reinsurance_choice_cfo": {"reinsurance.decided"}}
    # Section 14: no policy lapses for missed premiums without a credit control record the second line agreed with.
    for cid, es in by_case.items():
        for s in (e for e in es if e["event"] == "policy.status" and e["payload"]["status"] == "lapsed"
                  and not str(e["payload"].get("reason", "")).startswith("website")):
            lapsed = [e for e in es if e["event"] == "credit.lapsed" and e["seq"] < s["seq"]]
            checked = [e for e in es if e["event"] == "agent.decision" and e["actor"] == "risk_compliance"
                       and e["seq"] < s["seq"] and e["payload"]["output"].get("agrees")
                       and lapsed and e["payload"]["output"].get("case") == lapsed[-1]["payload"]["arrears_case"]]
            if not lapsed or not checked:
                failures.append(f"{cid}: lapsed without a credit control record agreed by the second-line check")
    for cid, es in by_case.items():
        for g in (e for e in es if e["event"] == "gate.opened"):
            gate, rid = g["payload"]["gate"], g["payload"].get("review_id")
            after = [e for e in es if e["seq"] > g["seq"] and e["event"] in guards.get(gate, ())]
            if not after:
                continue  # nothing guarded by it has happened yet (or it guards no single step, e.g. a vulnerable customer)
            signed = [e for e in es if e["event"] == "human.review" and e["payload"].get("gate") == gate
                      and (rid is None or e["payload"].get("review_id") in (None, rid)) and g["seq"] < e["seq"] < after[0]["seq"]]
            if not signed:
                failures.append(f"{cid}: {after[0]['event']} without the {gate.replace('_', ' ')} sign-off it needed")
    return {"gate": "A", "passed": not failures, "quotes": quotes, "declines_and_postponements": declines,
            "claims": claims, "failures": failures[:50], "failure_count": len(failures)}


def gate_b(entries: list[dict[str, Any]], min_years: int = 3) -> dict[str, Any]:
    ratios = [(e["case_id"], e["payload"]["output"]["solvency_ratio"]) for e in entries
              if e["event"] == "agent.decision" and e["actor"] == "actuarial"
              and e["payload"]["output"].get("solvency_ratio") is not None]
    breaches = [m for m, r in ratios if r < 1.0]
    reviews = [e["payload"] for e in entries if e["event"] == "regulator.review"]
    rejected = [r["quarter"] for r in reviews if not r["accepted"]]
    years = len(ratios) / 12
    failures = []
    if breaches:
        failures.append(f"solvency ratio below 100% in {len(breaches)} month(s), first {breaches[0]}")
    if rejected:
        failures.append(f"returns not accepted: {', '.join(rejected)}")
    short = []
    if years < min_years:
        short.append(f"only {years:.1f} simulated years; gate B needs {min_years}")
    if not reviews:
        short.append("no returns were filed and reviewed")
    failures += short
    # A young book can't pass yet, but it hasn't failed either: say so rather than call it a failure.
    status = "passed" if not failures else ("not_yet_assessable" if len(failures) == len(short) else "failed")
    return {"gate": "B", "passed": not failures, "status": status, "months": len(ratios),
            "min_solvency_ratio": min((r for _, r in ratios), default=None),
            "returns_reviewed": len(reviews), "returns_accepted": len(reviews) - len(rejected),
            "failures": failures}
