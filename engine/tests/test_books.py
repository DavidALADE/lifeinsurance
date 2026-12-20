"""Section 17: the general ledger and monthly accounts."""

import pytest

from insurer.books import CHART, Books, UnbalancedJournal, score_planted
from insurer.ledger import Ledger
from insurer.sim.light import run_light


@pytest.fixture(scope="module")
def year():
    company, _ = run_light(months=12, applicants_per_month=40, seed=3, ledger=Ledger(None))
    return company


@pytest.fixture(scope="module")
def planted():
    company, _ = run_light(months=12, applicants_per_month=40, seed=3, ledger=Ledger(None),
                           plant_posting_errors={"2027-03": "wrong_account", "2027-07": "missed_accrual",
                                                 "2027-11": "reversal_twice"})
    return company


def test_unbalanced_journal_is_refused():
    b = Books()
    with pytest.raises(UnbalancedJournal):
        b.post("2027-01-31", "half a journal", [("1000", 10.0), ("4000", -9.99)], "test")
    with pytest.raises(UnbalancedJournal):
        b.post("2027-01-31", "no such account", [("9999", 1.0), ("4000", -1.0)], "test")
    assert b.journals == [] and all(v == 0 for v in b.balances.values())
    b.post("2027-01-31", "balanced", [("1000", 10.0), ("4000", -10.0)], "test")
    assert b.balance("1000") == 10.0 and b.balance("4000") == -10.0


def test_every_account_has_a_plain_definition():
    for code, (name, kind, line, definition) in CHART.items():
        assert kind in ("asset", "liability", "equity", "income", "expense"), code
        assert name and line and len(definition) > 20, code


def test_every_month_agrees_with_every_record(year):
    assert len(year.books.months) == 12
    for m in year.books.months:
        bad = {k: v for k, v in m["checks"].items() if not v["agrees"]}
        assert not bad, (m["month"], bad)
        assert m["bridge_agrees"], m["month"]
        dr, cr = m["trial_balance_totals"]
        assert dr == cr


def test_own_funds_equal_the_actuarial_agents_to_the_penny(year):
    for row, m in zip(year.monthly, year.books.months):
        assert row["own_funds_gbp"] == m["own_funds_gbp"], row["month"]


def test_the_close_runs_the_ledger_checks(year):
    close = year.money.closes[year.books.months[-1]["month"]]
    names = [c["check"] for c in close["checklist"]]
    assert "ledger_own_funds" in names and "ledger_bank" in names
    assert close["status"] == "closed"


def test_year_end_moves_profit_to_retained_profit(year):
    income = [c for c, v in CHART.items() if v[1] in ("income", "expense")]
    assert all(year.books.balances[c] == 0 for c in income)
    assert year.books.balance("3100") != 0
    assert any(j["kind"] == "year_end" for j in year.books.journals)


def test_every_planted_posting_error_stops_the_close(planted):
    s = score_planted(planted.books, planted.money.closes)
    assert s["planted"] == 3 and s["stopped"] == 3, s
    kinds = {r["kind"]: r for r in s["rows"]}
    assert "ledger_claims_payable" in kinds["wrong_account"]["checks_failed"]
    assert "ledger_technical_provisions" in kinds["missed_accrual"]["checks_failed"]
    assert "ledger_bank" in kinds["reversal_twice"]["checks_failed"]
    assert all(r["corrected"] for r in s["rows"])  # the CFO's signature puts it right


def test_after_the_correction_the_next_month_is_clean(planted):
    by = {m["month"]: m for m in planted.books.months}
    for month in ("M2027-04", "M2027-08", "M2027-12"):
        assert all(v["agrees"] for v in by[month]["checks"].values()), month
    # and the year ends with the same own funds as the Actuarial agent
    assert planted.monthly[-1]["own_funds_gbp"] == planted.books.months[-1]["own_funds_gbp"]
