"""Phase 1 full simulation: open data, markets, the regulator and gates A and B."""

import json
import threading
from http.server import ThreadingHTTPServer

import pytest

from insurer.agents.risk_compliance import rule_alerts
from insurer.data import gilt_curves, hazard_ratios, imd_multipliers, life_table
from insurer.gates import gate_a, gate_b
from insurer.ledger import Ledger
from insurer.sim.light import run_full
from insurer.sim.markets import RateScenario
from insurer.sim.regulator import review
from insurer.sim.world import _band, annual_death_rate, average_relative_risk, relative_risk
from insurer.synth.population import census_population


# ---- open data tables ------------------------------------------------------------

def test_ons_life_table_is_sane():
    t = life_table()
    assert len(t["M"]) == 101 and len(t["F"]) == 101
    assert t["M"][40] > t["F"][40]
    assert t["M"][30] < t["M"][50] < t["M"][70] < t["M"][90]


def test_deprivation_raises_death_rates():
    k = imd_multipliers()
    assert k[1]["M"] > k[5]["M"] > k[10]["M"]
    assert k[1]["F"] > 1 > k[10]["F"]


def test_nhanes_effects_point_the_right_way():
    hr = hazard_ratios()
    for f in ("current_smoker", "diabetes", "hypertension", "heart_attack", "bmi_40_plus"):
        assert hr[f] > 1, f


def test_gilt_curves_cover_2016_to_2026():
    c = gilt_curves()
    assert c[0][0].startswith("2016-01") and c[-1][0] >= "2026-01"
    assert set(c[0][1]) == set(range(1, 26))


# ---- deaths rescaled to the UK -----------------------------------------------------

def test_rescaling_keeps_average_relative_risk_at_one():
    avg = average_relative_risk()
    people = census_population(4000, seed=0)
    from insurer.agents.sales import age_on
    sums = {}
    for p in people:
        key = (p.applicant.sex, _band(age_on(p.applicant.date_of_birth, "2027-01-01")))
        sums.setdefault(key, []).append(relative_risk(p.true_health) / avg[key])
    for key, v in sums.items():
        if len(v) > 300:
            assert 0.9 < sum(v) / len(v) < 1.1, key


def test_smokers_die_more_than_non_smokers():
    from dataclasses import replace
    p = census_population(1, seed=2)[0]
    smoker = replace(p, true_health=replace(p.true_health, smoker=True))
    never = replace(p, true_health=replace(p.true_health, smoker=False))
    assert annual_death_rate(smoker, "2027-01-01") > 2 * annual_death_rate(never, "2027-01-01")


# ---- markets ------------------------------------------------------------------------

def test_historical_rates_replay_in_order():
    r = RateScenario("historical", "2022-01")
    assert r.label == "historical:2022-01-31"
    r.step()
    assert r.label == "historical:2022-02-28"


def test_bootstrap_rates_are_reproducible():
    a, b = RateScenario("bootstrap", seed=4), RateScenario("bootstrap", seed=4)
    for _ in range(24):
        assert a.step() == b.step()


# ---- a three-year company ------------------------------------------------------------

@pytest.fixture(scope="module")
def three_years():
    return run_full(years=3, applicants_per_month=30, seed=7, mortality_scale=5)


def test_gates_a_and_b_pass(three_years):
    _, s = three_years
    assert s["gates"]["A"]["passed"], s["gates"]["A"]["failures"]
    assert s["gates"]["B"]["passed"], s["gates"]["B"]["failures"]
    assert s["returns"] == {"filed": 12, "accepted_by_regulator": 12}


def test_assets_move_with_gilt_yields(three_years):
    company, _ = three_years
    moves = [e["payload"]["revaluation_gbp"] for e in company.ledger if e["event"] == "market.update"]
    assert len(moves) == 36 and any(m > 0 for m in moves) and any(m < 0 for m in moves)


def test_gates_can_be_checked_from_the_ledger_file(three_years, tmp_path):
    company, _ = three_years
    path = tmp_path / "l.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in company.ledger))
    from insurer.__main__ import main
    assert main(["gates", str(path)]) == 0


def test_gate_a_fails_if_a_decline_was_never_signed(three_years):
    company, _ = three_years
    entries = list(company.ledger)
    declined = {e["case_id"] for e in entries if e["event"] == "case.closed"
                and e["payload"]["status"] in ("declined", "postponed")}
    assert declined
    cut = [e for e in entries if not (e["event"] == "human.review" and e["case_id"] in declined)]
    assert not gate_a(cut)["passed"]


def test_gate_b_fails_on_a_solvency_breach(three_years):
    company, _ = three_years
    entries = [dict(e) for e in company.ledger]
    for e in entries:
        if e["event"] == "agent.decision" and e["actor"] == "actuarial":
            e["payload"] = {**e["payload"], "output": {**e["payload"]["output"], "solvency_ratio": 0.9}}
            break
    assert not gate_b(entries)["passed"]


def test_regulator_catches_a_wrong_return(three_years):
    company, _ = three_years
    f = json.loads(json.dumps(company.filings[-1]))
    f["returns"]["claims_summary"]["paid_gbp"] += 1000
    f["returns"]["solvency_summary"]["solvency_ratio"] = 0.8
    res = review(f, company.ledger)
    checks = {x["check"] for x in res["findings"]}
    assert not res["accepted"] and {"claims_reconciliation", "scr_coverage"} <= checks


def test_risk_flags_a_pricing_basis_that_is_too_light():
    alerts = rule_alerts({"mortality_experience": {"actual_deaths": 30, "expected_deaths": 10.0,
                                                   "actual_to_expected": 3.0}})
    assert any(a["area"] == "pricing_basis" and a["severity"] == "high" for a in alerts)


# ---- the public sandbox can run a whole company with nobody signing -------------------

def test_sandbox_runs_a_bounded_simulation_and_simulated_sign_off():
    import urllib.request

    from insurer.sandbox.server import Sandbox, make_handler
    sb = Sandbox(today="2027-01-01")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(sb))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def post(path, body):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        status, out = post("/api/simulations", {"years": 1, "applicants_per_month": 10, "seed": 3})
        assert status == 200 and out["summary"]["gates"]["A"]["passed"] and len(out["monthly"]) == 12
        assert post("/api/simulations", {"years": 50})[0] == 400
        post("/api/applications", {"applicant": {"first_name": "A", "last_name": "B", "date_of_birth": "1980-01-01",
                                                 "postcode": "M1", "occupation_class": 1},
                                   "cover": {"sum_assured": 900000, "term_years": 20},
                                   "health": {"height_cm": 170, "weight_kg": 70, "smoker": False,
                                              "units_alcohol_per_week": 5}})
        assert sb.company.pending_reviews()
        status, out = post("/api/reviews/simulated", {})
        assert status == 200 and out["signed"] >= 1 and not sb.company.pending_reviews()
    finally:
        server.shutdown()


# ---- pricing basis: the Actuarial Agent proposes, the Chief Actuary signs ---------------

def test_basis_proposal_uses_published_credibility():
    from insurer.agents.actuarial import propose_scale
    assert propose_scale(1.0, 30, 10.0) == (round(1 + (10 / 100) ** 0.5 * 2, 4), round((10 / 100) ** 0.5, 4))
    assert propose_scale(1.0, 1000, 100.0)[0] == 2.0  # never more than double in one step
    assert propose_scale(1.0, 0, 0.0) == (1.0, 0.0)


def test_basis_changes_only_after_the_chief_actuary_signs():
    from insurer.company import Company
    from insurer.orchestrator import Orchestrator, ReviewError
    o = Orchestrator(today="2027-01-01")
    c = Company(o, start="2027-01-01")
    c.actual_deaths, c.expected_deaths = 40, 10.0
    out = c.review_basis()
    assert out["change_proposed"] and o.basis["mortality_scale"] == 1.0
    r = next(r for r in c.reviews.values() if r.gate == "basis_change")
    with pytest.raises(ReviewError):
        c.review(r.review_id, "Sam", "Chief Finance Officer", approve=True)
    c.review(r.review_id, "Kim", "Chief Actuary", approve=True)
    assert o.basis["mortality_scale"] == out["proposed_scale"] > 1
    assert c.actual_deaths == 0 and any(e["event"] == "basis.changed" for e in c.ledger)


def test_a_heavier_basis_raises_new_quotes_but_replay_still_matches():
    from insurer.orchestrator import Orchestrator
    from insurer.schema import Applicant, CoverRequest, HealthDeclaration
    o = Orchestrator(today="2027-01-01")
    a = Applicant("T", "A", "B", "1980-01-01", "M1", 1, "a@example.invalid")
    h = HealthDeclaration(170, 70, False, 5)
    first = o.submit(a, CoverRequest(200_000, 20), h)
    o.basis = {**o.basis, "mortality_scale": 2.0, "id": "X+MS2"}
    second = o.submit(a, CoverRequest(200_000, 20), h)
    assert second.artefacts["pricing"]["monthly_premium_gbp"] > first.artefacts["pricing"]["monthly_premium_gbp"]
    assert o.replay(first.case_id)["match"] and o.replay(second.case_id)["match"]


def test_ons_starting_basis_runs():
    _, s = run_full(years=1, applicants_per_month=20, seed=2, basis="ons")
    assert s["gates"]["A"]["passed"] and s["last_month"]["basis"].startswith("ONS-2023-25")


# ---- standard-lives basis (David, 18 Dec 2026) -------------------------------------------

def test_standard_lives_basis_matches_its_published_study():
    from insurer.agents.pricing import STANDARD_LIVES_BASIS as B
    from insurer.agents.standard_lives import study
    r = study(n=20_000, seed=42, applicants="census")
    assert abs(r["selection"] - B["selection"]) < 0.02
    assert abs(r["smoker_factor"] - B["smoker_factor"]) < 0.1


def test_standard_lives_are_cheaper_for_non_smokers_and_dearer_for_smokers():
    from insurer.agents.pricing import ONS_BASIS, STANDARD_LIVES_BASIS, annual_premium
    assert annual_premium(31, 25, 250_000, 1.0, False, STANDARD_LIVES_BASIS) < annual_premium(31, 25, 250_000, 1.0, False, ONS_BASIS)
    assert annual_premium(31, 25, 250_000, 1.0, True, STANDARD_LIVES_BASIS) > annual_premium(31, 25, 250_000, 1.0, True, ONS_BASIS)


# ---- buyer mix (build plan section 1, 18 Dec 2026) --------------------------------------

def test_buyer_basis_matches_its_published_study():
    from insurer.agents.pricing import BUYER_BASIS as B
    from insurer.agents.standard_lives import study
    r = study(n=20_000, seed=42, applicants="buyers")
    assert abs(r["selection"] - B["selection"]) < 0.02
    assert abs(r["smoker_factor"] - B["smoker_factor"]) < 0.1


def test_buyers_are_older_and_less_deprived_than_the_population():
    from insurer.synth.population import buyer_population
    census, buyers = census_population(6000, seed=5), buyer_population(6000, seed=5)
    mean = lambda ps, f: sum(f(p) for p in ps) / len(ps)
    imd = lambda p: p.applicant.imd_decile
    born = lambda p: int(p.applicant.date_of_birth[:4])
    assert mean(buyers, imd) > mean(census, imd) + 0.3
    assert mean(buyers, born) < mean(census, born) - 2


def test_buyer_mix_table_is_the_published_fca_figures():
    from insurer.data import life_cover_holding
    h = life_cover_holding()
    assert h["imd_decile"]["1"] == 0.19 and h["imd_decile"]["10"] == 0.33
    assert h["age_band"]["45-54"] == 0.43 and h["age_band"]["18-24"] == 0.09


def test_buyer_basis_is_the_default_and_cheaper_than_standard_lives():
    from insurer.agents.pricing import BUYER_BASIS, STANDARD_LIVES_BASIS, annual_premium
    from insurer.orchestrator import Orchestrator
    assert Orchestrator().basis["id"] == "ONS-2023-25-BUY"
    assert annual_premium(31, 25, 250_000, 1.0, False, BUYER_BASIS) < annual_premium(31, 25, 250_000, 1.0, False, STANDARD_LIVES_BASIS)
