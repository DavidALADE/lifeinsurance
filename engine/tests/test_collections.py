"""Section 13: collections and the money trail (simulated bank, matching, reconciliation, month-end close)."""

import random

import pytest

from insurer.agents.collections import CollectionsAgent, working_days_before
from insurer.agents.finance import FinanceAgent
from insurer.agents.base import AgentContext
from insurer.gates import gate_a
from insurer.money import score_planted
from insurer.sim import bank as B
from insurer.sim.light import run_light


def ctx(inputs, provider=None):
    c = AgentContext(vault=None, today="2027-03-01", inputs=inputs)
    if provider is not None:
        c.provider = provider
    return c


# ---- the bank's calibration ------------------------------------------------------------------------------------

def test_miss_rate_averages_the_fca_figure_and_follows_deprivation():
    rates = [B.six_month_miss_rate(d) for d in range(1, 11)]
    assert sum(rates) / 10 == pytest.approx(0.11)
    assert rates[0] / rates[-1] == pytest.approx(48 / 17)
    assert all(a > b for a, b in zip(rates, rates[1:]))
    # A prioritised bill: about 0.3 of bill-missers miss it, spread over six months.
    assert B.monthly_onset(None) == pytest.approx(1 - (1 - 0.3 * 0.11) ** (1 / 6))


def test_a_cancelled_instruction_keeps_failing_until_a_new_one():
    bank = B.SimulatedBank(seed=3)
    bank.mandates["P1"] = "cancelled"
    item = [{"policy_id": "P1", "amount": 20.0, "reference": "LKFP1-202703"}]
    r = bank.collect(item, lambda pid: {"imd_decile": 5}, "2027-03-01")
    assert r[0]["code"] == "1" and r[0]["reason"] == "Instruction cancelled"
    assert [ln["type"] for ln in bank.statement] == ["dd_credit", "dd_unpaid"] and bank.balance == 0
    bank.new_mandate("P1")
    bank.episodes.clear()
    bank.rng = random.Random(0)
    assert bank.collect(item, lambda pid: None, "2027-04-01")[0]["paid"]  # a visitor's policy always pays here


# ---- the Collections Agent -------------------------------------------------------------------------------------

def test_collection_file_skips_dead_instructions_and_gives_notice_of_a_new_amount():
    out = CollectionsAgent().run(None, ctx({"task": "run", "month": "2027-03", "collection_date": "2027-03-01",
                                            "policies": [
        {"policy_id": "A", "premium": 30.0, "mandate": "active", "last_amount": 30.0},
        {"policy_id": "B", "premium": 25.0, "mandate": "active", "last_amount": 31.0},
        {"policy_id": "C", "premium": 40.0, "mandate": "cancelled", "last_amount": 40.0}]})).output
    assert [i["policy_id"] for i in out["items"]] == ["A", "B"] and out["total_gbp"] == 55.0
    assert out["not_collected"][0]["policy_id"] == "C"
    assert out["advance_notices"] == [{"policy_id": "B", "new_amount": 25.0, "send_by": "2027-02-15"}]
    assert working_days_before("2027-03-01", 10) == "2027-02-15"  # ten working days, weekends skipped


def allocate(receipts, owed, references=None, provider=None):
    return CollectionsAgent().run(None, ctx({"task": "allocate", "receipts": receipts, "owed": owed,
                                             "references": references or {}}, provider))


def test_transfers_are_matched_by_reference_then_by_a_unique_amount_else_suspense():
    owed = [{"policy_id": "A", "arrears_gbp": 30.0, "references": ["LKFA-202703"]},
            {"policy_id": "B", "arrears_gbp": 12.5, "references": ["LKFB-202703"]},
            {"policy_id": "C", "arrears_gbp": 12.5, "references": ["LKFC-202703"]}]
    rec = [{"line": 1, "date": "2027-03-31", "amount": 30.0, "reference": "LKFA-202703"},
           {"line": 2, "date": "2027-03-31", "amount": 30.0, "reference": ""},
           {"line": 3, "date": "2027-03-31", "amount": 12.5, "reference": ""},
           {"line": 4, "date": "2027-03-31", "amount": 20.0, "reference": "LKFD-202703"}]
    out = allocate(rec, owed, {"D": ["LKFD-202703"]}).output["allocations"]
    assert [(a["action"], a["policy_id"]) for a in out] == [
        ("clear_arrears", "A"),  # by reference
        ("suspense", None),  # A no longer owes anything, and nobody else owes £30
        ("suspense", None),  # B and C both owe £12.50: the rules can't tell
        ("refund_overpayment", "D")]  # D owes nothing: paid twice, so it goes back


class Pick:
    """A stand-in model that proposes a policy for an ambiguous transfer."""
    uses_model = True

    def __init__(self, pid):
        self.pid = pid

    def complete(self, req):
        from insurer.models.base import ModelResponse, request_hash
        return ModelResponse({"policy_id": self.pid, "why": "test"}, "fake", "fake-vendor", "fake-1", request_hash(req))

    def describe(self):
        return {"provider": "fake"}


def test_a_model_may_pick_between_candidates_but_never_outside_them():
    owed = [{"policy_id": "B", "arrears_gbp": 12.5, "references": []},
            {"policy_id": "C", "arrears_gbp": 12.5, "references": []},
            {"policy_id": "E", "arrears_gbp": 99.0, "references": []}]
    rec = [{"line": 3, "date": "2027-03-31", "amount": 12.5, "reference": ""}]
    ok = allocate(rec, owed, provider=Pick("C"))
    assert ok.output["allocations"][0]["policy_id"] == "C" and ok.output["allocations"][0]["matched_by"] == "model"
    bad = allocate(rec, owed, provider=Pick("E"))  # E doesn't owe £12.50
    assert bad.output["allocations"][0]["action"] == "suspense"
    assert "MODEL_OUTPUT_INVALID_USED_RULES" in bad.reasons


# ---- Finance: reconciliation and the close ---------------------------------------------------------------------

def test_reconciliation_matches_one_for_one_and_lists_what_it_cannot_explain():
    st = [{"line": 1, "date": "d", "type": "dd_credit", "amount": 55.0, "reference": "BACS"},
          {"line": 2, "date": "d", "type": "bank_charge", "amount": -26.0, "reference": "CHARGES"},
          {"line": 3, "date": "d", "type": "dd_unpaid", "amount": -25.0, "reference": "X"}]
    book = [{"date": "d", "type": "dd_credit", "amount": 55.0, "reference": "BACS"},
            {"date": "d", "type": "receipt", "amount": 31.17, "reference": "PHANTOM"}]
    out = FinanceAgent().run(None, ctx({"task": "reconcile", "month": "M", "statement": st, "cash_book": book})).output
    assert out["matched"] == 1
    assert [t["action"] for t in out["to_explain"]] == ["post_expense"]
    assert sorted(u["side"] for u in out["unexplained"]) == ["bank", "books"]


FACTS = {"items_sent": 3, "results_posted": 3, "unexplained": 0, "bank_balance": 10.0, "book_balance": 10.0,
         "arrears_policies_gbp": 5.0, "arrears_control_gbp": 5.0, "suspense_items": 0,
         "suspense_over_30_days_undecided": 0, "ceded_gbp": 1.0, "ceded_expected_gbp": 1.0,
         "journal_total_gbp": 4.0, "cash_movement_gbp": 4.0}


def test_the_books_close_only_when_every_check_passes():
    ok = FinanceAgent().run(None, ctx({"task": "close", "month": "M", "facts": FACTS}))
    assert ok.output["status"] == "closed" and ok.needs_human is None
    off = FinanceAgent().run(None, ctx({"task": "close", "month": "M", "facts": {**FACTS, "book_balance": 41.17}}))
    assert off.output["failed"] == ["bank_reconciled"] and off.needs_human == "month_end_close"


# ---- the whole money trail, month by month ---------------------------------------------------------------------

@pytest.fixture(scope="module")
def year():
    return run_light(months=12, applicants_per_month=60, seed=7, plant_book_errors={"2027-05"})[0]


def test_a_year_of_collections_closes_and_finds_every_planted_problem(year):
    mt = year.money
    assert len(mt.months) == 12
    sc = score_planted(year)
    assert sc["planted"] >= 12 and sc["wrong"] == 0, sc["misses"]
    assert mt.bank.balance == pytest.approx(mt.book_balance, abs=0.005)  # the books equal the bank to the penny
    arrears = sum(p["arrears_gbp"] for p in year.policies.values())
    assert arrears == pytest.approx(mt.arrears_control, abs=0.005)


def test_a_planted_error_in_the_books_needs_the_cfo_and_is_corrected(year):
    by = {m["month"]: m for m in year.money.months}
    may = by["M2027-05"]
    assert may["close"]["status"] == "closed_with_sign_off" and may["close"]["failed"] == ["bank_reconciled"]
    assert [u["reference"] for u in may["reconciliation"]["unexplained"]] == ["PLANTED-2027-05"]
    assert all(m["close"]["status"] == "closed" for k, m in by.items() if k != "M2027-05")
    entries = list(year.ledger)
    signed = [e for e in entries if e["event"] == "human.review" and e["payload"]["gate"] == "month_end_close"]
    assert len(signed) == 1 and signed[0]["actor_type"] == "simulated_human"
    assert gate_a(entries)["passed"]


def test_old_suspense_goes_to_a_person_before_any_refund(year):
    entries = list(year.ledger)
    refunds = [e for e in entries if e["event"] == "suspense.refunded"]
    for r in refunds:
        assert any(e["event"] == "human.review" and e["payload"]["gate"] == "suspense_decision"
                   and e["case_id"] == r["case_id"] and e["seq"] < r["seq"] for e in entries)


def test_same_seed_same_money_trail():
    a = run_light(months=4, applicants_per_month=40, seed=11)[0].money.months
    b = run_light(months=4, applicants_per_month=40, seed=11)[0].money.months
    assert a == b
