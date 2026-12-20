"""Section 8: the nightly back-office run on the synthetic book plus visitors' anonymised policies."""

from insurer.gates import gate_b
from insurer.sim.nightly import VisitorBook, run_nightly

LAUNCH = "2026-12-18"


def visitor(i, issued="2026-12-18", closure=None, claim=None):
    return {"id": f"V-{i:016x}", "issued_at": issued, "start_date": issued, "end_date": "2051-12-18",
            "age_next_birthday": 31, "smoker": False, "occupation_class": 1, "sum_assured": 250000, "term_years": 25,
            "monthly_premium": 30.77, "rating_multiplier": 1.0, "underwriting_outcome": "standard",
            "basis": "ONS-2023-25-BUY", "status": "in_force", "closure": closure, "claim": claim}


def test_visitor_book_places_joins_and_ends_by_night():
    book = VisitorBook([visitor(1), visitor(2, "2026-12-20", {"type": "lapsed", "recorded_at": "2026-12-22",
                                                               "effective_date": "2027-02-01", "refund_gbp": 0}),
                        dict(visitor(3), age_next_birthday=None)], LAUNCH)
    assert sorted(book.joins) == [0, 2]
    assert list(book.ends) == [4]
    assert book.skipped == 1


def test_a_night_runs_visitors_through_the_back_office():
    pols = [visitor(1), visitor(2, "2026-12-19"),
            visitor(3, "2026-12-19", {"type": "cancelled_cooling_off", "recorded_at": "2026-12-20",
                                      "effective_date": "2026-12-19", "refund_gbp": 30.77}),
            visitor(4, "2026-12-18", {"type": "claim_paid", "recorded_at": "2026-12-21", "effective_date": "2026-12-21",
                                      "refund_gbp": 0},
                    {"decision": "pay_full", "amount_gbp": 250000, "premium_refund_gbp": 0})]
    r = run_nightly(pols, LAUNCH, "2026-12-23", applicants_per_month=20)
    assert r["night"] == 6 and len(r["monthly"]) == 6
    assert r["book"]["visitor_policies"] == 4
    assert r["book"]["visitor_status"] == {"in_force": 2, "cancelled": 1, "claim_paid": 1}
    assert r["solvency_ratio"] > 1.0
    assert r["summary"]["gates"]["A"]["passed"]
    assert r["summary"]["gates"]["B"]["status"] == "not_yet_assessable"
    # Same inputs, same figures: anyone can rerun a night.
    again = run_nightly(pols, LAUNCH, "2026-12-23", applicants_per_month=20)
    assert [m["solvency_ratio"] for m in again["monthly"]] == [m["solvency_ratio"] for m in r["monthly"]]


def test_gate_b_says_when_a_young_book_cant_be_judged_yet():
    assert gate_b([], min_years=3)["status"] == "not_yet_assessable"
    breach = [{"event": "agent.decision", "actor": "actuarial", "case_id": "2027-01",
               "payload": {"output": {"solvency_ratio": 0.9}}}]
    assert gate_b(breach, min_years=3)["status"] == "failed"


def test_a_night_publishes_the_collections_desk():
    r = run_nightly([visitor(1)], LAUNCH, "2026-12-21", applicants_per_month=30)
    c = r["collections"]
    assert c["month"]["month"] == r["simulated_month"]
    assert c["close_pack"]["status"] in ("closed", "needs_sign_off")
    assert c["balances"]["bank_gbp"] == c["balances"]["books_gbp"]
    assert c["planted_problems"]["wrong"] == 0
