"""Section 22: the executive dashboard reads the Company data rows, follows its published thresholds and says where
every number comes from."""

from insurer import analytics as A
from insurer import executive as X
from insurer.ledger import Ledger
from insurer.sim.light import run_full


def _run(months=6, seed=1):
    company, _ = run_full(years=1, applicants_per_month=30, seed=seed, ledger=Ledger(None), months_override=months)
    rows = A.monthly_dataset(company)
    return company, rows, X.executive(company, rows, A.reconcile(company, rows), ledger_verified=company.ledger.verify().ok)


def test_eight_tiles_each_with_source_owner_refresh_and_a_published_threshold():
    _, _, ex = _run()
    tiles = ex["tiles"]
    assert [t["id"] for t in tiles] == ["solvency", "own_funds", "growth", "collections", "mortality", "fairness", "people", "controls"]
    for t in tiles:
        assert t["source"] and t["owner"] and t["refresh"] and t["checked_by"] and t["thresholds"] and t["why"]
        assert t["status"] in X.STATUS_LABEL and t["status_label"] == X.STATUS_LABEL[t["status"]]
        assert t["detail"].startswith("https://lifeinsurance.davidalade.com/")
        assert all(m in A.IDS for m in t["measures"]), t["id"]
        assert len(t["trend"]) <= 12


def test_every_number_equals_the_company_data_rows():
    _, rows, ex = _run()
    t = {x["id"]: x for x in ex["tiles"]}
    last = rows[-1]
    assert t["solvency"]["headline"]["value"] == last["solvency_ratio"]
    assert t["own_funds"]["headline"]["value"] == last["own_funds_gbp"]
    assert t["growth"]["headline"]["value"] == last["in_force"]
    assert t["growth"]["extra"][0]["value"] == last["policies_issued"]
    assert t["collections"]["headline"]["value"] == last["first_time_collection_rate"]
    assert t["collections"]["extra"][0]["value"] == last["arrears_gbp"]
    assert t["mortality"]["headline"]["value"] == last["actual_to_expected_deaths"]
    assert t["fairness"]["headline"]["value"] == last["complaints_per_1000"]
    assert t["people"]["headline"]["value"] == last["sign_offs"]
    for tile in ex["tiles"]:
        key = tile["trend_measure"]
        assert [p["value"] for p in tile["trend"]] == [r[key] for r in rows[-12:]]


def test_profit_this_year_equals_the_books():
    company, _, ex = _run()
    profit = next(t for t in ex["tiles"] if t["id"] == "own_funds")["extra"][0]["value"]
    assert profit == round(sum(m["profit_gbp"] for m in company.books.months), 2)


def test_statuses_follow_the_thresholds():
    assert [X.solvency_status(r) for r in (1.6, 1.5, 1.4, 1.3, 1.29, None)] == \
        ["on_track", "on_track", "watch", "watch", "act", "too_early"]
    assert [X.collections_status(r) for r in (0.99, 0.98, 0.97, 0.959)] == ["on_track", "on_track", "watch", "act"]
    assert X.mortality_status(1.5, 5.0) == "too_early"
    assert [X.mortality_status(r, 20.0) for r in (1.0, 1.3, 0.6, 1.5)] == ["on_track", "watch", "watch", "act"]
    assert X.fairness_status(4, 5) == "too_early"
    assert [X.fairness_status(u, 20) for u in (5, 10, 15, 16)] == ["on_track", "watch", "watch", "act"]
    assert [X.growth_status(s) for s in (1, 0.5, 0)] == ["on_track", "watch", "act"]
    assert X.controls_status(True, []) == "on_track"
    assert X.controls_status(True, ["medium"]) == "watch"
    assert X.controls_status(True, ["high"]) == "act"
    assert X.controls_status(False, []) == "act"


def test_a_failed_check_turns_controls_to_act():
    company, rows, _ = _run()
    rec = A.reconcile(company, rows)
    rec[0] = {**rec[0], "passed": False}
    ex = X.executive(company, rows, rec, ledger_verified=True)
    assert next(t for t in ex["tiles"] if t["id"] == "controls")["status"] == "act"


def test_a_sign_off_left_from_an_earlier_month_is_overdue():
    company, rows, _ = _run()
    from insurer.company import Review
    company.reviews["R999999"] = Review("R999999", "large_sum_assured", "CASE-X", "2027-01-15", "underwriting", {})
    ex = X.executive(company, rows, A.reconcile(company, rows), ledger_verified=True)
    people = next(t for t in ex["tiles"] if t["id"] == "people")
    assert people["status"] == "act" and people["extra"][1]["value"] == 1


def test_the_data_map_names_an_owner_and_a_keeping_rule_for_every_store():
    _, _, ex = _run()
    assert len(ex["data_path"]) >= 5
    assert all(s["store"] and s["holds"] and s["kept"] and s["owner"] and s["checked"] for s in ex["data_stores"])
