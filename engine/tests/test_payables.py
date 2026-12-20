"""Section 18: paying money out. Invoices against contract and budget, approval limits, the weekly payment run,
bank detail changes and the second signature on large claims."""

import pytest

from insurer.agents.base import AgentContext
from insurer.agents.finance import FinanceAgent
from insurer.agents.payables import PayablesAgent
from insurer.ledger import Ledger
from insurer.gates import gate_a
from insurer.orchestrator import ReviewError
from insurer.payables import score_planted
from insurer.sim.light import run_light
from insurer.sim.suppliers import SupplierWorld

CONTRACTS = SupplierWorld().contract_file()


def check(inv, contract="SUP-04", seen=(), budget=None):
    ctx = AgentContext(vault=None, today="2027-01-01", inputs={
        "invoice": {"period": "2027-01", "quantity": 100, "supplier_id": contract, **inv},
        "contract": CONTRACTS.get(contract), "seen": list(seen),
        "budget": budget or {"category": "administration", "ytd_budget_gbp": 1e9, "ytd_approved_gbp": 0}})
    return PayablesAgent().run(None, ctx)


def test_invoice_rules():
    ok = check({"number": "A1", "amount": 260.0})
    assert ok.output["decision"] == "approve" and ok.needs_human is None
    over = check({"number": "A2", "amount": 300.0})
    assert over.needs_human == "invoice_exception" and over.output["recommend"] == "reject"
    dup = check({"number": "A3", "amount": 260.0}, seen=[{"number": "A1", "period": "2027-01", "amount": 260.0,
                                                          "quantity": 100, "status": "approved"}])
    assert dup.output["decision"] == "reject" and "DUPLICATE_INVOICE" in dup.reasons
    same_no = check({"number": "A1", "amount": 260.0}, seen=[{"number": "A1", "period": "2026-12", "amount": 1.0,
                                                              "quantity": 1, "status": "paid"}])
    assert same_no.output["decision"] == "reject"
    unknown = check({"number": "Q1", "amount": 100.0}, contract=None)
    assert unknown.needs_human == "invoice_exception" and "UNCONTRACTED_SUPPLIER" in unknown.reasons
    budget = check({"number": "A4", "amount": 260.0}, budget={"category": "administration", "ytd_budget_gbp": 200,
                                                              "ytd_approved_gbp": 0})
    assert budget.needs_human == "invoice_exception" and budget.output["recommend"] == "approve"


def test_approval_limits():
    assert check({"number": "R1", "amount": 7_500.0, "quantity": 1}, contract="SUP-01").needs_human == "invoice_over_5k"
    big = dict(CONTRACTS["SUP-01"], rate=30_000.0)
    ctx = AgentContext(vault=None, today="2027-01-01", inputs={
        "invoice": {"number": "R2", "period": "2027-01", "quantity": 1, "supplier_id": "SUP-01", "amount": 30_000.0},
        "contract": big, "seen": [], "budget": {"category": "running", "ytd_budget_gbp": 1e9, "ytd_approved_gbp": 0}})
    assert PayablesAgent().run(None, ctx).needs_human == "invoice_over_25k"


def test_bank_change_always_goes_to_a_person():
    ctx = AgentContext(vault=None, today="2027-01-01", inputs={"task": "bank_change", "contract": CONTRACTS["SUP-02"],
                                                               "request": {"request_id": "BCR-1", "supplier_id": "SUP-02"}})
    r = PayablesAgent().run(None, ctx)
    assert r.needs_human == "supplier_bank_change" and "number on file" in r.output["instruction"]


def test_payment_run_pays_only_approved_invoices_to_details_on_file():
    line = {"number": "X", "supplier_id": "SUP-01", "amount": 10.0, "status": "approved", "approved_by": "payables",
            "paid_on": None, "pay_to": "00-00-00 / 1", "details_on_file": "00-00-00 / 1"}
    lines = [line, {**line, "number": "Y", "pay_to": "00-00-00 / 9"}, {**line, "number": "Z", "approved_by": "finance"},
             {**line, "number": "W", "status": "pending"}]
    ctx = AgentContext(vault=None, today="2027-01-01", inputs={"task": "payment_run", "run_date": "2027-01-08", "lines": lines})
    out = FinanceAgent().run(None, ctx).output
    assert [p["number"] for p in out["paid"]] == ["X"]
    assert {h["number"] for h in out["held"]} == {"Y", "Z", "W"} and out["total_gbp"] == 10.0


@pytest.fixture(scope="module")
def year():
    company, _ = run_light(months=12, applicants_per_month=100, seed=3, ledger=Ledger(None))
    return company


def test_every_planted_problem_is_handled_and_nothing_is_paid_to_a_fraudster(year):
    s = score_planted(year)
    assert s["planted"] > 0 and s["handled"] == s["planted"], s["misses"]
    assert s["paid_to_fraudster"] == 0


def test_yearly_expenses_within_5_percent_of_the_formula(year):
    d = year.payables
    budget, approved = sum(d.budget["2027"].values()), sum(d.approved["2027"].values())
    assert abs(approved - budget) <= 0.05 * budget


def test_every_month_agrees_and_sign_offs_come_first(year):
    for m in year.books.months:
        assert all(v["agrees"] for v in m["checks"].values()), m["month"]
        assert "suppliers" in m["checks"]
    assert gate_a(list(year.ledger))["passed"]


def test_no_one_approves_and_pays_the_same_invoice(year):
    d = year.payables
    paid = [i for i in d.invoices.values() if i.get("paid_on")]
    assert paid and all(i["approved_by"] != "finance" for i in paid)
    assert all(r["released_by"] == "finance" for r in d.runs)


def test_large_claims_carry_two_signatures_from_different_people(year):
    entries = list(year.ledger)
    big = [e for e in entries if e["event"] == "claim.settled" and e["payload"]["paid_gbp"] > 250_000]
    assert big
    for s in big:
        signs = [e for e in entries if e["case_id"] == s["case_id"] and e["event"] == "human.review" and e["seq"] < s["seq"]
                 and e["payload"]["gate"] in ("claim_decision", "large_claim_second_signature")]
        assert {e["payload"]["gate"] for e in signs} == {"claim_decision", "large_claim_second_signature"}
        assert len({e["actor"] for e in signs}) == 2


def test_the_second_signature_cannot_be_the_first_signer():
    from insurer.company import Company
    from insurer.orchestrator import Orchestrator
    company = Company(Orchestrator(ledger=Ledger(None), today="2027-01-01"))
    company.payables = object()  # runs the section 18 controls
    company.policies["P1"] = {"policy_id": "P1", "status": "claim_notified"}
    company.claims["CL1"] = {"claim_id": "CL1", "policy_id": "P1", "status": "open", "decision": "pay_full",
                             "amount_gbp": 400_000.0, "sum_assured": 400_000.0}
    first = company._open_review("claim_decision", "P1", "claims", {"claim_id": "CL1", "amount_gbp": 400_000.0,
                                                                    "premium_refund_gbp": 0.0})
    company.review(first.review_id, "Ada", "Claims manager", approve=True)
    assert company.claims["CL1"]["status"] == "open"  # not paid on one signature
    second = next(r for r in company.reviews.values() if r.gate == "large_claim_second_signature")
    with pytest.raises(ReviewError):
        company.review(second.review_id, "Ada", "Senior claims handler", approve=True)
    company.review(second.review_id, "Ben", "Senior claims handler", approve=True)
    assert company.claims["CL1"]["status"] == "settled" and company.claims["CL1"]["paid_gbp"] == 400_000.0
