"""Section 15: the team's work queue and measures."""

from insurer import analytics as A
from insurer.queue import WorkQueue, working_days_after, working_days_between
from insurer.team_check import year


def test_ticket_due_rounds_and_on_time():
    q = WorkQueue()
    for d in ("2027-01-01", "2027-02-01", "2027-03-01"):
        q.start_round(d)
    q.rounds = q.rounds[:1]
    t = q.open("arrears_case", "AC1", "credit_control", "agent", "2027-01-04", "2027-02-03")
    p = q.open("lapse_decision", "R1", "Customer care lead", "person", "2027-01-01", None)
    q.start_round("2027-02-01")
    q.close("R1", "2027-02-01", "approved")  # a person's ticket is due in the next round: on time
    assert q.on_time(p) is True
    assert q.on_time(t) is None  # not due yet (due in the round dated 1 March)
    q.start_round("2027-03-01")
    q.start_round("2027-04-01")
    assert q.on_time(t) is False  # still open a round after it fell due
    q.close("AC1", "2027-04-01", "lapsed")
    assert q.on_time(t) is False
    assert q.view(t, "2027-04-01")["days_open"] == 87


def test_a_ticket_is_never_opened_twice_and_never_closes_before_it_opened():
    q = WorkQueue()
    q.start_round("2027-01-01")
    a = q.open("unmatched_receipt", "BANK-1", "collections", "agent", "2027-01-20", "2027-02-19")
    assert q.open("unmatched_receipt", "BANK-1", "collections", "agent", "2027-01-20", "2027-02-19") is a
    q.close("BANK-1", "2027-01-01", "matched")
    assert a["closed"] == "2027-01-20"


def test_working_days():
    assert working_days_after("2027-01-29", 1) == "2027-02-01"  # Friday -> Monday
    assert working_days_between("2027-01-31", "2027-02-01") == 1
    assert working_days_between("2027-02-01", "2027-02-01") == 0


def test_a_year_of_the_team():
    c = year(seed=3, applicants=30)
    q = c.queue
    kinds = {t["kind"] for t in q.tickets.values()}
    assert {"arrears_case", "month_end_close", "close_sign_off", "reconciliation_difference"} <= kinds
    # a failed close: the agent's ticket goes to the CFO, whose sign-off also clears the month's differences
    diffs = [t for t in q.tickets.values() if t["kind"] == "reconciliation_difference"]
    assert diffs and all(t["outcome"].startswith("corrected") for t in diffs)
    signed = [t for t in q.tickets.values() if t["kind"] == "close_sign_off"]
    assert len(signed) == 3 and all(t["owner"] == "Chief Finance Officer" for t in signed)
    # every arrears case in the queue is a credit control case, and closes with that case's outcome
    cases = {x["case_id"]: x for x in c.credit.all_cases()}
    for t in q.tickets.values():
        if t["kind"] == "arrears_case":
            assert t["ref"] in cases and (t["outcome"] or None) == cases[t["ref"]].get("outcome")
    rows = A.monthly_dataset(c)
    assert all(c_["passed"] for c_ in A.reconcile(c, rows))
    assert sum(r["queue_opened"] for r in rows) == len(q.tickets)
    assert sum(r["queue_closed"] for r in rows) == sum(t["closed_round"] is not None and t["closed_round"] <= len(q.rounds) for t in q.tickets.values())
    assert [r["close_items_open"] for r in rows if r["month"][1:] in ("2027-03", "2027-07", "2027-11")] == [1, 1, 1]
    assert all(r["planted_caught_share"] in (None, 1.0) for r in rows)
