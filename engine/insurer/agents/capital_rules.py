"""The Finance agent's published capital rules (build plan section 19): the capital ladder, the 12-month solvency
projection with its stress bands, the three-month cash rule and the yearly reinsurance review.

The ladder (own funds as a share of the capital requirement, SCR):

    step        below   what happens (each step adds to the one above)
    appetite    150%    the Finance agent writes a capital plan
    slow        130%    new business is halved and the reinsurer takes 20 points more of every policy
    recovery    110%    new business stops and the owners are asked for capital (only what keeps the projection
                        at 150% after the extra reinsurance)
    regulator   100%    the simulated regulator is told the same day

The step is the worse of where the ratio is today and where the projection says it will be within 12 months, so
the company acts before a breach, not after it. While today's ratio is 130% or more, a projection alone takes the
company no further than "slow": it reinsures more and slows sales early, but doesn't stop selling or call on the
owners for a forecast. A move to a worse step waits for the Chief Finance Officer and then
the board (both simulated, labelled). The company steps back only after three calm months in a row: months in
which today's ratio and the whole base projection are at least 20 points above the line of the step it is on (so
it doesn't step back and forth as the projection moves); that move is signed the same way. Telling the regulator is never held for a signature.

The projection (a simplification, stated on the page): own funds move by their recent monthly trend; the capital
requirement grows at the book's recent monthly growth; and at the next yearly mortality review (each January) the
reserves are revalued on the assumption the band describes. Bands:

    base             the deaths so far since the last review stand and the rest of the year runs as the basis
                     expects: the scale the review would then propose, with the credibility it will have
    deaths_plus_25   deaths 25% above the basis from now on, fully recognised at the review
    deaths_minus_20  deaths 20% below the basis
    gilt_shock       the base band after gilt yields jump 1.5 points (one and a half times the 1-point rate shock)

Cash: at least three months of expected net claims and costs, plus claims agreed or waiting to be paid. The
Investment agent keeps that much in cash, inside its mandate.

Reinsurance review (once a year, December): every option's cost and capital effect; the choice is the cheapest
option whose base band stays at or above 150% and whose deaths_plus_25 and gilt_shock bands stay at or above 110%
for the next 12 months; the treaty in force is kept if it meets the rule and costs no more than 10% above the
cheapest. If none meets the rule, the one with the highest deaths_plus_25 minimum. The Chief Actuary and then
the CFO sign it (simulated, labelled).
"""

from __future__ import annotations

import math
from typing import Any

STEPS = ("normal", "appetite", "slow", "recovery", "regulator")
THRESHOLDS = {"appetite": 1.50, "slow": 1.30, "recovery": 1.10, "regulator": 1.00}
STEP_TEXT = {"normal": "Within appetite (150% or more)", "appetite": "Below appetite: capital plan",
             "slow": "Below 130%: slow new business, reinsure more",
             "recovery": "Below 110%: recovery plan (stop new business, raise capital)",
             "regulator": "Below 100%: regulator told the same day"}
STEP_ACTIONS = {"normal": [], "appetite": ["capital_plan"], "slow": ["capital_plan", "slow_new_business", "reinsure_more"],
                "recovery": ["capital_plan", "stop_new_business", "reinsure_more", "raise_capital"],
                "regulator": ["capital_plan", "stop_new_business", "reinsure_more", "raise_capital", "notify_regulator"]}
NEW_BUSINESS_SHARE = {"normal": 1.0, "appetite": 1.0, "slow": 0.5, "recovery": 0.0, "regulator": 0.0}
CALM_MONTHS_TO_STEP_BACK = 3
STEP_BACK_MARGIN = 0.20  # a calm month: today's ratio and the whole base projection 20 points clear of the step's line
HORIZON = 12
GILT_SHOCK_MULTIPLE = 1.5
CASH_MONTHS = 3
CAPITAL_ROUND_GBP = 100_000
REVIEW_BASE_MIN, REVIEW_STRESS_MIN = 1.50, 1.10
KEEP_WITHIN = 0.10  # the review keeps the treaty in force if it meets the rule and costs within 10% of the cheapest
BANDS = ("base", "deaths_plus_25", "deaths_minus_20", "gilt_shock")
CREDIBILITY_DEATHS, MAX_STEP = 100, 2.0  # as the Actuarial agent's basis review


def step_of(ratio: float | None) -> str:
    if ratio is None:
        return "normal"
    for s in ("regulator", "recovery", "slow", "appetite"):
        if ratio < THRESHOLDS[s]:
            return s
    return "normal"


def worse(a: str, b: str) -> str:
    return a if STEPS.index(a) >= STEPS.index(b) else b


def experience_factor(actual: int, expected: float, expected_per_month: float, months_to_review: int) -> float:
    """The mortality scale factor the next review would propose if the deaths so far stand and the rest of the year
    runs as the basis expects (so one early death doesn't swing the projection)."""
    rest = expected_per_month * months_to_review
    total = expected + rest
    if total <= 0:
        return 1.0
    z = min(1.0, math.sqrt(total / CREDIBILITY_DEATHS))
    return min(MAX_STEP, max(1 / MAX_STEP, 1 + z * (actual - expected) / total))


def revalue_scales(actual: int, expected: float, expected_per_month: float, months_to_review: int) -> dict[str, float]:
    """The mortality multipliers (on today's basis) the Actuarial agent revalues the book at for the bands."""
    return {"experience": round(experience_factor(actual, expected, expected_per_month, months_to_review), 4),
            "deaths_plus_25": 1.25, "deaths_minus_20": 0.80}


def project(of0: float, scr0: float, reval: dict[str, dict], inp: dict, keep_ratio: float = 1.0,
            of_adjust: float = 0.0) -> dict[str, list[float]]:
    """Solvency ratio for each of the next 12 months, by band. reval: the Actuarial agent's revaluations
    ({"experience"|"deaths_plus_25"|"deaths_minus_20": {own_funds_gbp, scr_gbp}}); keep_ratio scales the trend for
    a treaty that keeps a different share; of_adjust: a one-off change to own funds now (a transfer)."""
    r = inp["months_to_review"]
    trend = inp.get("trend_gbp", 0.0) * keep_ratio
    growth = inp.get("growth", 0.0)
    claims = inp.get("claims_kept_month_gbp", 0.0) * keep_ratio
    m_e = inp.get("scales", {}).get("experience", 1.0)
    gilt = GILT_SHOCK_MULTIPLE * inp.get("rate_scr_gbp", 0.0) * keep_ratio
    spec = {"base": ("experience", 0.0, 0.0), "deaths_plus_25": ("deaths_plus_25", 1.25 - m_e, 0.0),
            "deaths_minus_20": ("deaths_minus_20", 0.80 - m_e, 0.0), "gilt_shock": ("experience", 0.0, gilt)}
    out = {}
    for band, (key, extra, shock) in spec.items():
        rv = reval[key]
        drop = of0 - (rv["own_funds_gbp"] + of_adjust)
        series = []
        for k in range(1, HORIZON + 1):
            of = of0 + k * trend - k * extra * claims - (drop if k >= r else 0.0) - shock
            scr = (rv["scr_gbp"] if k >= r else scr0) * (1 + growth) ** k
            series.append(round(of / scr, 3) if scr else None)
        out[band] = series
    return out


def _min(series: list) -> float | None:
    vals = [v for v in series if v is not None]
    return min(vals) if vals else None


def rule_step(ratio: float | None, base_min: float | None) -> tuple[str, str, str]:
    """(step by today's ratio, step by the projection, the step the rules call for)."""
    actual = step_of(ratio)
    projected = step_of(base_min)
    if projected == "regulator":  # the regulator is told about a breach, not a projection
        projected = "recovery"
    # A projection alone moves the company at most to "slow" while today's ratio is still 130% or more: it
    # reinsures more and slows sales early, but doesn't stop selling or call on the owners for a forecast.
    if (ratio or 0) >= THRESHOLDS["slow"] and STEPS.index(projected) > STEPS.index("slow"):
        projected = "slow"
    return actual, projected, worse(actual, projected)


def capital(inp: dict[str, Any]) -> tuple[dict[str, Any], list[str], str | None]:
    v = inp["valuation"]
    of0, scr0, ratio = v["own_funds_gbp"], v["scr_gbp"], v["solvency_ratio"]
    bands = project(of0, scr0, v["revaluations"], inp)
    mins = {b: _min(s) for b, s in bands.items()}
    current = inp.get("current_step", "normal")
    actual, projected, target = rule_step(ratio, mins["base"])
    reasons = [f"RATIO_{round((ratio or 0) * 100)}PCT", f"STEP_NOW_{actual.upper()}", f"PROJECTED_{projected.upper()}"]
    calm = inp.get("calm_months", 0)
    proposal = None
    if STEPS.index(target) > STEPS.index(current):
        proposal, calm = target, 0
        reasons.append(f"MOVE_UP_TO_{target.upper()}")
    elif STEPS.index(target) < STEPS.index(current) and (
            current == "regulator" or min(ratio or 0, mins["base"] or 0) >= THRESHOLDS[current] + STEP_BACK_MARGIN):
        calm += 1
        if calm >= CALM_MONTHS_TO_STEP_BACK:
            proposal = target
            reasons.append(f"STEP_BACK_TO_{target.upper()}_AFTER_{calm}_CALM_MONTHS")
        else:
            reasons.append(f"CALM_MONTH_{calm}_OF_{CALM_MONTHS_TO_STEP_BACK}")
    else:
        calm = 0
    # Capital to raise in recovery: enough to keep the base band at 150% after the extra reinsurance.
    raise_gbp = 0.0
    step_for_actions = proposal or current
    if "raise_capital" in STEP_ACTIONS[step_for_actions] and STEPS.index(step_for_actions) > STEPS.index(current):
        more = inp.get("reinsure_more")
        if more:
            keep = more["keep_ratio"]
            proj = project(more["now"]["own_funds_gbp"] + more["transfer_gbp"], more["now"]["scr_gbp"],
                           {k: {**x, "own_funds_gbp": x["own_funds_gbp"] + more["transfer_gbp"]}
                            for k, x in more["revaluations"].items()}, inp, keep_ratio=keep)
            base_scr = more["revaluations"]["experience"]["scr_gbp"]
        else:
            proj, base_scr = bands, v["revaluations"]["experience"]["scr_gbp"]
        worst = _min(proj["base"])
        if worst is not None and worst < THRESHOLDS["appetite"]:
            short = (THRESHOLDS["appetite"] - worst) * base_scr * (1 + inp.get("growth", 0.0)) ** HORIZON
            raise_gbp = float(math.ceil(short / CAPITAL_ROUND_GBP) * CAPITAL_ROUND_GBP)
    need = round(CASH_MONTHS * (inp.get("claims_kept_month_gbp", 0.0) + inp.get("costs_month_gbp", 0.0))
                 + inp.get("claims_owed_gbp", 0.0), 2)
    cash = inp.get("cash_gbp", 0.0)
    liquidity = {"cash_gbp": round(cash, 2), "need_gbp": need, "met": cash >= need - 0.005,
                 "months_covered": round(cash / (need / CASH_MONTHS), 1) if need else None}
    reasons.append("CASH_COVERS_3_MONTHS" if liquidity["met"] else "CASH_BELOW_3_MONTHS")
    notify = ratio is not None and ratio < THRESHOLDS["regulator"] and not inp.get("regulator_told_this_breach")
    if notify:
        reasons.append("REGULATOR_TOLD_SAME_DAY")
    out = {"month": inp["month"], "ratio": ratio, "step_now": current, "step_by_ratio": actual,
           "step_by_projection": projected, "proposed_step": proposal, "calm_months": calm,
           "actions": [a for a in STEP_ACTIONS[proposal] if a not in STEP_ACTIONS[current]] if proposal and
           STEPS.index(proposal) > STEPS.index(current) else (["resume_new_business"] if proposal else []),
           "new_business_share": NEW_BUSINESS_SHARE[proposal] if proposal else NEW_BUSINESS_SHARE[current],
           "raise_capital_gbp": raise_gbp, "projection": bands, "projected_min": mins,
           "months_to_review": inp["months_to_review"], "scales": inp.get("scales"),
           "trend_gbp": round(inp.get("trend_gbp", 0.0), 2), "growth": round(inp.get("growth", 0.0), 5),
           "liquidity": liquidity, "notify_regulator": notify}
    return out, reasons, ("capital_step" if proposal else None)


def reinsurance_review(inp: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Compare every treaty option on cost and capital; choose by the published rule."""
    m_e = inp.get("scales", {}).get("experience", 1.0)
    current = inp["treaty"]
    keep_now = 1 - current["quota_share"]
    rows = []
    for o in inp["options"]:
        t = o["treaty"]
        adj = o["transfer_gbp"]
        reval = {k: {**x, "own_funds_gbp": x["own_funds_gbp"] + adj} for k, x in o["revaluations"].items()}
        proj = project(o["now"]["own_funds_gbp"] + adj, o["now"]["scr_gbp"], reval, inp,
                       keep_ratio=(1 - t["quota_share"]) / keep_now if keep_now else 1.0)
        mins = {b: _min(s) for b, s in proj.items()}
        commission = o["premiums_ceded_year_gbp"] * t["reinsurance_commission"]
        cost = o["premiums_ceded_year_gbp"] - commission - o["expected_claims_ceded_year_gbp"] * m_e
        rows.append({"treaty": t, "cost_year_gbp": round(cost, 2), "transfer_gbp": round(-adj, 2),
                     "ratio_now": round((o["now"]["own_funds_gbp"] + adj) / o["now"]["scr_gbp"], 3) if o["now"]["scr_gbp"] else None,
                     "scr_gbp": o["now"]["scr_gbp"], "projected_min": mins,
                     "meets_rule": (mins["base"] or 0) >= REVIEW_BASE_MIN and (mins["deaths_plus_25"] or 0) >= REVIEW_STRESS_MIN
                     and (mins["gilt_shock"] or 0) >= REVIEW_STRESS_MIN})
    ok = [r for r in rows if r["meets_rule"]]
    keep = next((r for r in ok if r["treaty"]["id"] == current["id"]), None)
    cheapest = min(ok, key=lambda r: (r["cost_year_gbp"], r["treaty"]["quota_share"])) if ok else None
    if keep is not None and keep["cost_year_gbp"] <= cheapest["cost_year_gbp"] * (1 + KEEP_WITHIN):
        choice = keep  # no change for a small saving: each change moves reserves and needs a new treaty
        reasons = ["CURRENT_TREATY_MEETS_THE_RULE_WITHIN_10PCT_OF_CHEAPEST"]
    elif ok:
        choice = cheapest
        reasons = ["CHEAPEST_OPTION_MEETING_THE_RULE"]
    else:
        choice = max(rows, key=lambda r: r["projected_min"]["deaths_plus_25"] or 0)
        reasons = ["NO_OPTION_MEETS_THE_RULE", "STRONGEST_UNDER_DEATHS_PLUS_25"]
    changed = choice["treaty"]["id"] != current["id"]
    reasons.append(f"CHOOSE_{choice['treaty']['id']}" + ("" if changed else "_NO_CHANGE"))
    return {"month": inp["month"], "current": current["id"], "chosen": choice["treaty"], "changed": changed,
            "options": rows, "rule": "cheapest option with base >= 150% and deaths +25% and gilt shock >= 110% for 12 months "
                    "(the treaty in force is kept if it qualifies and costs within 10% of the cheapest)"}, reasons
