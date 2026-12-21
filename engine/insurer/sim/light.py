"""Run the company: every agent on synthetic customers, month by month,
with fake money.

Light run (no `rates`): fixed illustrative yields, a few months.
Full run (`rates` given): Bank of England gilt curves move every month, assets
are marked to market, reserves are discounted on the curve, and a simulated
regulator reviews every filed return; run it for several years and check the
ledger with `insurer.gates`. Deaths always come from ONS and NHANES-based rates.

Human sign-offs are made by clearly labelled simulated reviewers that accept
the agent's proposal (actor_type "simulated_human" in the ledger), so the
company can run unattended. Pass `humans=False` to leave every gate waiting for
a real person instead, for example in the public sandbox.
"""

from __future__ import annotations

import random
from collections import Counter
from typing import Any

from ..company import INITIAL_CAPITAL_GBP, Company
from ..ledger import Ledger
from ..limits import GATES
from ..models.config import ModelConfig
from ..agents.underwriting import simulated_referral
from ..orchestrator import Orchestrator
from ..queue import WorkQueue
from ..credit import CreditDesk, credit_month
from ..books import Books
from ..payables import PayablesDesk, payables_month, payment_runs
from ..capital import CapitalDesk, capital_month, large_claims, shock_curve
from ..money import MoneyTrail, collection_run, pay_and_close, reconcile_and_explain
from .bank import SimulatedBank
from .payers import PayerBehaviour
from .markets import RateScenario
from .regulator import review_new_filings
from .suppliers import SupplierWorld
from .world import World


PAYABLES_GATES = ("invoice_exception", "invoice_over_5k", "invoice_over_25k", "supplier_bank_change")
# Opened by another signature in the same round: the second signer signs in that round too.
SECOND_SIGNATURES = ("large_claim_second_signature", "capital_step_board", "reinsurance_choice_cfo")


def simulated_humans(company: Company, accepts, gates=None) -> int:
    """Sign every waiting gate as the agent proposed (or only the gates named). Returns how many were signed."""
    n = 0
    o = company.orchestrator
    for item in (list(o.pending_reviews()) if gates is None else []):
        gate = GATES[item["gate"]]
        name = f"Simulated {gate.signer_role}"
        uw = item.get("underwriting") or {}
        if item["gate"] == "underwriting_referral":
            ok, rm, postpone = simulated_referral(uw)
            o.review(item["case_id"], name, gate.signer_role, approve=ok, rating_multiplier=rm, note="simulated",
                     actor_type="simulated_human", postpone=postpone)
        else:
            o.review(item["case_id"], name, gate.signer_role, approve=True, note="simulated",
                     actor_type="simulated_human")
        company.quote_decision(o.cases[item["case_id"]], accepts)
        n += 1
    # A claim over £250,000 opens its second signature when the first is given: the second Claims person signs it in
    # the same round (and nothing else opened by a signature moves forward a round).
    n += _sign_company_reviews(company, gates)
    if gates is None:
        n += _sign_company_reviews(company, SECOND_SIGNATURES)
    return n


def _sign_company_reviews(company: Company, gates) -> int:
    n = 0
    for r in [r for r in company.reviews.values() if r.status == "pending" and (gates is None or r.gate in gates)]:
        role = GATES[r.gate].signer_role
        approve, note = True, "simulated"
        if r.gate == "invoice_exception":  # section 18: the Finance manager reads the agent's finding
            approve = r.proposal.get("recommend") == "approve"
        elif r.gate == "supplier_bank_change":  # called back on the number on file: only the real supplier confirms
            approve = bool(company.payables.call_back(r.subject_id)) if company.payables.call_back else False
            note = "simulated: called back on the number on file; " + ("confirmed" if approve else "the supplier knew nothing of it")
        company.review(r.review_id, f"Simulated {role}", role, approve=approve, note=note,
                       actor_type="simulated_human")
        n += 1
    return n


def run_light(months: int = 12, applicants_per_month: int = 100, seed: int = 1, start: str = "2027-01-01",
              models: ModelConfig | None = None, ledger: Ledger | None = None, humans: bool = True,
              mortality_scale: float = 1.0, rates: RateScenario | None = None,
              basis: str = "ons-buyers", applicants: str = "buyers", visitors=None,
              plant_book_errors=(), plant_posting_errors=None, plant_shocks=None) -> tuple[Company, dict[str, Any]]:
    """plant_book_errors: months (YYYY-MM) to plant a cash book error in; plant_posting_errors: {month: kind} of
    general ledger posting errors (validation only, see insurer/books.py); plant_shocks: {month: kind} of capital
    shocks (validation only, see insurer/capital.py)."""
    from ..agents.pricing import BASES
    o = Orchestrator(ledger=ledger, today=start, models=models)
    o.basis = dict(BASES[basis])
    company = Company(o, start=start)
    # The starting basis is signed like any later change: by the Chief Actuary, here a labelled
    # simulated reviewer (or left unsigned when simulated humans are switched off).
    o.ledger.append(case_id=f"BASIS-{start[:7]}", actor="Chief Actuary (simulated)" if humans else "orchestrator",
                    actor_type="simulated_human" if humans else "system", event="basis.adopted",
                    payload={"basis": o.basis, "signed_by": "Chief Actuary (simulated)" if humans else None})
    world = World(seed=seed, start=start, mortality_scale=mortality_scale, applicant_mix=applicants)
    company.money = MoneyTrail(SimulatedBank(seed=seed), plant_book_error=set(plant_book_errors))
    company.credit = CreditDesk(behaviour=PayerBehaviour(seed=seed))
    company.queue = WorkQueue()
    company.books = Books(plant=dict(plant_posting_errors or {}), month=start[:7])
    suppliers = SupplierWorld(seed=seed)
    company.payables = PayablesDesk(contracts=suppliers.contract_file(), call_back=suppliers.call_back,
                                    disputed=suppliers.disputed, world=suppliers)
    company.capital = CapitalDesk(plant=dict(plant_shocks or {}))
    company.capital.treaties.append({"from": start, "treaty": dict(company.capital.treaty), "why": "starting treaty",
                                     "signed_by": None, "transfer_gbp": 0.0})
    company.books.post(start, "Share capital paid in", [("1010", INITIAL_CAPITAL_GBP), ("3000", -INITIAL_CAPITAL_GBP)],
                       "company.opened", "orchestrator", "capital", "CAPITAL")

    def payer(pid):  # what the bank's simulation knows about the payer; None for a visitor's policy
        p = company.policies[pid]
        if p.get("visitor"):
            return None
        return {"imd_decile": world.people[p["applicant_id"]].applicant.imd_decile}

    audit_rng = random.Random(seed * 31 + 7)
    # Visitors' policies (section 8) have their own, real events, so the simulated world only acts on its own people.
    synthetic = lambda: [p for p in company.in_force() if not p.get("visitor")]  # noqa: E731
    for m in range(months):
        company.month_marks.append(len(o.ledger))
        company.queue.start_round(company.today)
        company.books.month = company.today[:7]
        if rates is not None:
            company.mark_to_market(shock_curve(company, rates.curve if m == 0 else rates.step()))
        if visitors is not None:
            visitors.apply(company, m)
        people = world.applicants(applicants_per_month, company.today)
        company.new_business([(p.applicant, p.cover, p.declared) for p in people], world.accepts_quote)
        for pid, msg, facts in world.contacts(synthetic()):
            company.contact(pid, msg, facts)
        for pid, note, evidence in world.deaths(synthetic(), company.today):
            company.claim(pid, note, evidence)
        for pid in large_claims(company):  # a planted shock (validation only)
            person = world.people[company.policies[pid]["applicant_id"]]
            company.claim(pid, {"date_of_death": company.today}, world.evidence(person))
        if humans:
            simulated_humans(company, world.accepts_quote)
        review_new_filings(company)
        pay = company.take_payments()
        col = collection_run(company, payer)
        rec = reconcile_and_explain(company, col["results"])
        cc = credit_month(company, col, rec, payer)
        payables_month(company, suppliers)
        if humans:  # the Finance manager and CFO work through the month's approvals and call-backs
            simulated_humans(company, world.accepts_quote, gates=PAYABLES_GATES)
        out = payment_runs(company)
        fin = company.collect(col["paid"], claims_paid=[a for a, _ in pay], refunds=[r for _, r in pay],
                              cleared=rec["cleared"], money=rec["money"], amounts=col["amounts"], lapses=cc["lapses"],
                              supplier_payments=out["paid_gbp"])
        acc: dict[str, Any] = {}

        def before_close():  # section 17: invest and value, then the ledger's month-end and its checks
            acc["inv"], acc["act"] = company.invest(), company.value()
            month = company.today[:7]
            settled = round(sum(c.get("paid_gbp", 0.0) for c in company.claims.values()
                                if (c.get("settled") or "")[:7] == month), 2)
            return company.books.month_end(company, acc["act"], fin, {"claims_settled_gbp": settled})

        pay_and_close(company, fin, col, rec, before_close=before_close)
        company.money.months[-1]["credit"] = cc["summary"]
        inv, act = acc["inv"], acc["act"]
        risk = company.oversee(act)
        if company.month_index % 3 == 2:
            company.report_quarter(act)
        if company.month_index % 12 == 11:
            company.review_basis()
        cap = capital_month(company, act)
        audit = company.audit(audit_rng)
        company.last_month_reports = {"risk": risk, "audit": audit}
        company.monthly.append({"month": company.month_id, "in_force": len(company.in_force()),
                                "solvency_ratio": act["solvency_ratio"], "own_funds_gbp": act["own_funds_gbp"],
                                "net_cash_flow_gbp": fin["net_cash_flow_gbp"],
                                "investment_income_gbp": round(sum(inv["income_gbp"].values()), 2),
                                "scr_gbp": act["scr_gbp"], "reserves_net_gbp": act["reserves_net_gbp"],
                                "gilt_10y": round(company.curve[10], 5) if company.curve else None,
                                "actual_to_expected_deaths": act["experience"]["actual_to_expected"],
                                "basis": act["basis"], "treaty": company.capital.treaty["id"],
                                "capital_step": cap["step_now"], "projected_min": cap["projected_min"]["base"],
                                "alerts": len(risk["alerts"]), "audit_findings": len(audit["findings"]),
                                "collections": _desk_line(company.money.months[-1])})
        before = len(company.in_force())
        company.close_month()
        # Section 22: count the book after the month's expiries, the same moment the books and the analytics check use.
        company.monthly[-1]["expired"] = before - company.in_force_at_month_end
        company.monthly[-1]["in_force"] = company.in_force_at_month_end
    if humans:
        simulated_humans(company, world.accepts_quote)
        review_new_filings(company)
    return company, summary(company)


def run_full(years: int = 5, applicants_per_month: int = 100, seed: int = 1, start: str = "2027-01-01",
             rates: str = "historical", rates_start: str = "2016-01", months_override: int | None = None,
             **kw) -> tuple[Company, dict[str, Any]]:
    scenario = RateScenario(kind=rates, start=rates_start, seed=seed)
    company, s = run_light(months=months_override or 12 * years, applicants_per_month=applicants_per_month, seed=seed, start=start,
                           rates=scenario, **kw)
    from ..gates import gate_a, gate_b
    entries = list(company.ledger)
    s["rates"] = {"kind": rates, "start": rates_start if rates == "historical" else "latest", "end": scenario.label}
    s["gates"] = {"A": gate_a(entries), "B": gate_b(entries, min_years=min(3, years))}
    return company, s


def _desk_line(m: dict[str, Any]) -> dict[str, Any]:
    """The month's collections figures for the monthly table (the full detail is in company.money.months)."""
    return {"collected_first_time_rate": m["collected_first_time_rate"], "unpaid": m["unpaid"],
            "arrears_gbp": m["arrears"]["gbp"], "lapses": m["lapses"],
            "unexplained": len(m["reconciliation"]["unexplained"]), "close": m["close"]["status"],
            "arrears_cases_opened": m.get("credit", {}).get("opened", 0),
            "saved": sum(m.get("credit", {}).get(f"closed_{k}", 0) for k in ("paid_up", "arrangement", "represented")),
            "payment_holidays": m.get("credit", {}).get("support_payment_holiday", 0)}


def summary(company: Company) -> dict[str, Any]:
    o = company.orchestrator
    decisions = [e for e in o.ledger if e["event"] == "agent.decision"]
    return {
        "months": len(company.monthly),
        "applications": len(o.cases),
        "new_business_outcomes": dict(Counter(c.status.value for c in o.cases.values())),
        "policies": dict(Counter(p["status"] for p in company.policies.values())),
        "claims": dict(Counter(c["decision"] for c in company.claims.values())),
        "complaints": {"opened": len(company.complaints),
                       "upheld": sum(bool(c["upheld"]) for c in company.complaints.values())},
        "human_sign_offs": dict(Counter(e["payload"]["gate"] for e in o.ledger if e["event"] == "human.review")),
        "decisions_by_agent": dict(Counter(e["actor"] for e in decisions)),
        "decisions_by_implementation": dict(Counter(e["payload"]["implementation"] for e in decisions)),
        "basis_changes": [e["payload"]["basis"]["id"] for e in o.ledger if e["event"] == "basis.changed"],
        "returns": {"filed": len(company.filings),
                    "accepted_by_regulator": sum(1 for e in o.ledger if e["event"] == "regulator.review"
                                                 and e["payload"]["accepted"])},
        "last_month": company.monthly[-1] if company.monthly else None,
        "ledger": {"entries": len(o.ledger), "verified": o.ledger.verify().ok, "head": o.ledger.head},
    }
