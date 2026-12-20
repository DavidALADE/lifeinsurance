"""Section 16: the monthly dataset, its agreement with the books, and the commentary rule."""

import csv
import io
import sys
from pathlib import Path

from insurer import analytics as A
from insurer.ledger import Ledger
from insurer.sim.light import run_full

ROOT = Path(__file__).resolve().parents[2]


def _run(months=6, seed=1):
    company, _ = run_full(years=1, applicants_per_month=30, seed=seed, ledger=Ledger(None), months_override=months)
    return company, A.monthly_dataset(company)


def test_one_row_per_month_with_every_measure_and_a_definition():
    company, rows = _run()
    assert [r["month"] for r in rows] == [m["month"] for m in company.monthly]
    assert all(set(r) == {"month", *A.IDS} for r in rows)
    assert len(set(A.IDS)) == len(A.IDS)
    assert all(m["definition"] and m["unit"] in {"count", "gbp", "share", "ratio", "rate", "flag", "days"} for m in A.MEASURES)


def test_dataset_agrees_with_the_books_and_is_reproducible():
    company, rows = _run()
    checks = A.reconcile(company, rows)
    assert all(c["passed"] for c in checks), checks
    assert rows == _run()[1]  # same seed, same figures


def test_reconciliation_catches_a_changed_figure():
    company, rows = _run()
    rows[2] = {**rows[2], "premiums_collected_gbp": rows[2]["premiums_collected_gbp"] + 10}
    failed = [c["check"] for c in A.reconcile(company, rows) if not c["passed"]]
    assert failed == ["premiums_match_journals"]


def test_rules_commentary_passes_the_number_rule_and_a_planted_number_does_not():
    _, rows = _run()
    text = A.rules_commentary(rows)
    assert rows[-1]["month"] in text
    assert A.check_commentary(text, rows)["passed"], A.check_commentary(text, rows)
    planted = text + " Claims paid were £987,654."
    assert A.check_commentary(planted, rows)["unknown_numbers"] == ["£987,654"]


def test_csv_alone_recomputes_the_published_totals():
    sys.path.insert(0, str(ROOT / "scripts"))
    from recompute_analytics import compare, recompute
    _, rows = _run()
    parsed = list(csv.DictReader(io.StringIO(A.to_csv(rows))))
    assert compare(recompute(parsed), A.totals(rows)) == []
