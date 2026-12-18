"""Run the company: all thirteen agents on synthetic customers, month by month,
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

from ..company import Company
from ..ledger import Ledger
from ..limits import GATES, LIMITS
from ..models.config import ModelConfig
from ..orchestrator import Orchestrator
from .markets import RateScenario
from .regulator import review_new_filings
from .world import World


def simulated_humans(company: Company, accepts) -> int:
    """Sign every waiting gate as the agent proposed. Returns how many were signed."""
    n = 0
    o = company.orchestrator
    for item in list(o.pending_reviews()):
        gate = GATES[item["gate"]]
        name = f"Simulated {gate.signer_role}"
        uw = item.get("underwriting") or {}
        if item["gate"] == "underwriting_referral":
            ok = uw.get("rating_multiplier", 1) <= LIMITS.max_rating_multiplier
            o.review(item["case_id"], name, gate.signer_role, approve=ok,
                     rating_multiplier=uw.get("rating_multiplier") if ok else None, note="simulated",
                     actor_type="simulated_human")
        else:
            o.review(item["case_id"], name, gate.signer_role, approve=True, note="simulated",
                     actor_type="simulated_human")
        company.quote_decision(o.cases[item["case_id"]], accepts)
        n += 1
    for r in [r for r in company.reviews.values() if r.status == "pending"]:
        role = GATES[r.gate].signer_role
        company.review(r.review_id, f"Simulated {role}", role, approve=True, note="simulated",
                       actor_type="simulated_human")
        n += 1
    return n


def run_light(months: int = 12, applicants_per_month: int = 100, seed: int = 1, start: str = "2027-01-01",
              models: ModelConfig | None = None, ledger: Ledger | None = None, humans: bool = True,
              mortality_scale: float = 1.0, rates: RateScenario | None = None,
              basis: str = "ons-buyers", applicants: str = "buyers", visitors=None) -> tuple[Company, dict[str, Any]]:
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
    audit_rng = random.Random(seed * 31 + 7)
    # Visitors' policies (section 8) have their own, real events, so the simulated world only acts on its own people.
    synthetic = lambda: [p for p in company.in_force() if not p.get("visitor")]  # noqa: E731
    for m in range(months):
        if rates is not None:
            company.mark_to_market(rates.curve if m == 0 else rates.step())
        if visitors is not None:
            visitors.apply(company, m)
        people = world.applicants(applicants_per_month, company.today)
        company.new_business([(p.applicant, p.cover, p.declared) for p in people], world.accepts_quote)
        for pid, msg, facts in world.contacts(synthetic()):
            company.contact(pid, msg, facts)
        for pid, note, evidence in world.deaths(synthetic(), company.today):
            company.claim(pid, note, evidence)
        if humans:
            simulated_humans(company, world.accepts_quote)
        review_new_filings(company)
        pay = company.take_payments()
        fin = company.collect(world.payments(synthetic()), claims_paid=[a for a, _ in pay],
                              refunds=[r for _, r in pay])
        inv = company.invest()
        act = company.value()
        risk = company.oversee(act)
        if company.month_index % 3 == 2:
            company.report_quarter(act)
        if company.month_index % 12 == 11:
            company.review_basis()
        audit = company.audit(audit_rng)
        company.last_month_reports = {"risk": risk, "audit": audit}
        company.monthly.append({"month": company.month_id, "in_force": len(company.in_force()),
                                "solvency_ratio": act["solvency_ratio"], "own_funds_gbp": act["own_funds_gbp"],
                                "net_cash_flow_gbp": fin["net_cash_flow_gbp"],
                                "investment_income_gbp": round(sum(inv["income_gbp"].values()), 2),
                                "scr_gbp": act["scr_gbp"], "reserves_net_gbp": act["reserves_net_gbp"],
                                "gilt_10y": round(company.curve[10], 5) if company.curve else None,
                                "actual_to_expected_deaths": act["experience"]["actual_to_expected"],
                                "basis": act["basis"],
                                "alerts": len(risk["alerts"]), "audit_findings": len(audit["findings"])})
        company.close_month()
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
