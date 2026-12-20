"""Section 19: capital, cash and reinsurance. The capital ladder, the 12-month projection, the cash rule, the yearly
reinsurance review, the treaty's share of each policy and the planted shocks."""

import pytest

from insurer.agents import capital_rules as rules
from insurer.agents.base import AgentContext
from insurer.agents.finance import FinanceAgent
from insurer.capital import score_shocks
from insurer.gates import gate_a
from insurer.ledger import Ledger
from insurer.reinsurance import make_treaty, share
from insurer.sim.light import run_light


def test_the_ladder_steps_by_ratio_and_projection():
    assert rules.rule_step(1.60, 1.55) == ("normal", "normal", "normal")
    assert rules.rule_step(1.45, 1.60)[2] == "appetite"
    assert rules.rule_step(1.20, 1.60)[2] == "slow"
    assert rules.rule_step(1.05, 1.60)[2] == "recovery"
    assert rules.rule_step(0.95, 1.60)[2] == "regulator"
    # a projection alone takes a company still at 130% or more no further than "slow"
    assert rules.rule_step(3.00, 0.80)[2] == "slow"
    # below 130% today, the projection can call for the recovery plan, but never for telling the regulator
    assert rules.rule_step(1.25, 0.80)[2] == "recovery"


def test_one_early_death_does_not_swing_the_projection():
    # one death against half expected, a month after the review: the rest of the year runs on the basis
    f = rules.experience_factor(actual=1, expected=0.5, expected_per_month=0.5, months_to_review=11)
    assert 1.0 < f < 1.05
    # a whole year of deaths 40% above the basis, with enough credibility, moves it a lot
    assert rules.experience_factor(actual=140, expected=100, expected_per_month=9, months_to_review=1) > 1.35


def _capital(ratio, reval_of, months_to_review=3, current="normal", calm=0, cash=1e6):
    v = {"own_funds_gbp": ratio * 1e6, "scr_gbp": 1e6, "solvency_ratio": ratio,
         "revaluations": {k: {"own_funds_gbp": reval_of, "scr_gbp": 1e6} for k in
                          ("experience", "deaths_plus_25", "deaths_minus_20")}}
    ctx = AgentContext(vault=None, today="2027-01-01", inputs={
        "task": "capital", "month": "M2027-09", "valuation": v, "months_to_review": months_to_review,
        "current_step": current, "calm_months": calm, "cash_gbp": cash, "claims_kept_month_gbp": 50_000,
        "costs_month_gbp": 40_000, "claims_owed_gbp": 0})
    return FinanceAgent().run(None, ctx)


def test_the_company_acts_on_the_projection_before_the_ratio_falls():
    res = _capital(ratio=2.0, reval_of=1.2e6)  # fine today, 120% once the review lands in 3 months
    assert res.output["projection"]["base"][1] == 2.0 and res.output["projection"]["base"][2] == 1.2
    assert res.output["proposed_step"] == "slow" and res.needs_human == "capital_step"
    assert set(res.output["actions"]) == {"capital_plan", "slow_new_business", "reinsure_more"}
    assert res.output["new_business_share"] == 0.5


def test_stepping_back_needs_three_calm_months():
    assert _capital(2.0, 2e6, current="slow", calm=0).output["proposed_step"] is None
    back = _capital(2.0, 2e6, current="slow", calm=2)
    assert back.output["proposed_step"] == "normal" and back.output["actions"] == ["resume_new_business"]


def test_the_regulator_is_told_the_same_day_without_a_signature():
    res = _capital(ratio=0.95, reval_of=0.95e6)
    assert res.output["notify_regulator"] and "REGULATOR_TOLD_SAME_DAY" in res.reasons


def test_cash_must_cover_three_months():
    short = _capital(2.0, 2e6, cash=200_000).output["liquidity"]
    assert short["need_gbp"] == 270_000 and not short["met"]
    assert _capital(2.0, 2e6, cash=300_000).output["liquidity"]["met"]


def test_the_treatys_share_of_each_policy():
    qs = make_treaty(0.5)
    assert share(100_000, qs) == 0.5 and share(2_000_000, qs) == 0.5
    surplus = make_treaty(0.5, 500_000)
    assert share(400_000, surplus) == 0.5
    assert share(1_000_000, surplus) == pytest.approx(0.75)  # keeps half of £500,000 of £1m
    assert make_treaty(0.95)["quota_share"] == 0.8  # never more than 80%


def _option(q, cost_premium, of=2e6, scr=1e6):
    t = make_treaty(q)
    return {"treaty": t, "transfer_gbp": 0.0, "now": {"own_funds_gbp": of, "scr_gbp": scr},
            "revaluations": {k: {"own_funds_gbp": of, "scr_gbp": scr} for k in ("experience", "deaths_plus_25", "deaths_minus_20")},
            "premiums_ceded_year_gbp": cost_premium, "expected_claims_ceded_year_gbp": 0.0}


def test_the_review_chooses_the_cheapest_option_that_meets_the_rule():
    inp = {"month": "M2027-12", "months_to_review": 1, "treaty": make_treaty(0.5),
           "options": [_option(0.5, 100_000, scr=2e6), _option(0.6, 120_000), _option(0.7, 150_000)]}
    out, reasons = rules.reinsurance_review(inp)
    assert out["chosen"]["quota_share"] == 0.6 and out["changed"]  # 50% fails: 100% under every band
    # the treaty in force is kept when it meets the rule and costs within 10% of the cheapest
    inp["treaty"] = make_treaty(0.7)
    inp["options"] = [_option(0.6, 100_000), _option(0.7, 105_000)]
    assert rules.reinsurance_review(inp)[0]["chosen"]["quota_share"] == 0.7


def test_uniform_shares_cede_as_before():
    base = {"month": "M2027-02", "collections": [{"policy_id": f"P{i}", "premium_gbp": 30.0, "paid": True,
                                                  "missed_before": 0} for i in range(10)],
            "claims_paid_gbp": [100_000.0]}
    old = FinanceAgent().run(None, AgentContext(vault=None, today="2027-02-01", inputs=base)).output
    new = FinanceAgent().run(None, AgentContext(vault=None, today="2027-02-01", inputs={
        **base, "treaty": make_treaty(0.5), "ceded_shares": {f"P{i}": 0.5 for i in range(10)},
        "claims_paid_shares": [0.5]})).output
    assert new["journal"] == old["journal"]


SHOCKS = {"2027-05": "reinsurer_slow", "2027-06": "large_claims", "2027-09": "gilt_crash"}


@pytest.fixture(scope="module")
def shocked():
    from insurer.sim.markets import RateScenario
    company, _ = run_light(months=18, applicants_per_month=100, seed=1, ledger=Ledger(None),
                           rates=RateScenario(kind="historical", start="2016-01", seed=1), plant_shocks=SHOCKS)
    return company


def test_every_planted_shock_gets_the_step_the_rules_call_for(shocked):
    rows = score_shocks(shocked)
    assert {r["kind"] for r in rows} == set(SHOCKS.values())
    assert all(r["right_step"] for r in rows), rows


def test_a_step_waits_for_the_cfo_and_then_the_board(shocked):
    desk = shocked.capital
    assert desk.actions, "the large claims should move the company up the ladder"
    for a in desk.actions:
        assert a["cfo"] == "Simulated Chief Finance Officer" and a["board"] == "Simulated Board"
    entries = list(shocked.ledger)
    for e in (e for e in entries if e["event"] == "capital.step_changed"):
        signed = [x for x in entries if x["case_id"] == e["case_id"] and x["event"] == "human.review"
                  and x["seq"] < e["seq"]]
        assert {x["payload"]["gate"] for x in signed} >= {"capital_step", "capital_step_board"}


def test_the_books_still_agree_and_sign_offs_come_first(shocked):
    assert all(c["status"] == "closed" for c in shocked.money.closes.values())
    assert gate_a(list(shocked.ledger))["passed"]
    owed = shocked.capital.recoveries_owed
    assert owed and all(r["paid"] for r in owed if r["due"] <= "2028-06")  # the slow reinsurer paid in the end
    assert shocked.books.balance("1400") == pytest.approx(
        sum(r["amount_gbp"] for r in owed if not r["paid"]), abs=0.01)


def test_the_reinsurance_choice_has_two_different_signers(shocked):
    entries = list(shocked.ledger)
    for e in (e for e in entries if e["event"] == "reinsurance.decided"):
        assert e["payload"]["chief_actuary"] and e["payload"]["cfo"] and e["payload"]["chief_actuary"] != e["payload"]["cfo"]
    assert any(e["event"] == "reinsurance.decided" for e in entries)
