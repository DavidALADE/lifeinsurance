"""Capital, cash and reinsurance (build plan section 19): the desk that runs the Finance agent's capital rules.

Each month, after the close, the Finance agent checks where the company stands on the capital ladder, projects
solvency 12 months ahead under four bands, and checks that cash covers three months of claims and costs (the rules
are in insurer/agents/capital_rules.py). A move up or down the ladder waits for the Chief Finance Officer and then
the board (simulated, labelled); only then do its actions happen. Telling the regulator about a breach is never held
for a signature. Each December the Finance agent compares reinsurance options, costed and valued by the Actuarial
agent; the Chief Actuary and then the CFO sign the choice, which applies to the whole book from January.

Money moves:

    a change of treaty    the company pays the reinsurer its extra share of the reserves (or is paid back), from
                          cash with the investment manager: Dr 4120 Reinsurance: in-force transfer, Cr 1010
    capital raised        the owners (simulated) pay in new shares: Dr 1010, Cr 3000 Share capital
    a slow reinsurer      (planted) recoveries are owed, not paid, for a while: Dr 1400 Reinsurance balances, Cr 5010;
                          paid three months later: Dr 1000, Cr 1400

Planted shocks (validation only): {month (YYYY-MM): kind}
    large_claims     the five largest policies in force die that month
    gilt_crash       gilt yields jump 2 points that month, and stay up
    reinsurer_slow   the reinsurer pays that month's and the next two months' recoveries three months late
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Any

from .agents import capital_rules as rules
from .reinsurance import DEFAULT_TREATY, MAX_QUOTA_SHARE, STEP_QUOTA_SHARE, make_treaty, review_options, share

SHOCK_KINDS = ("large_claims", "gilt_crash", "reinsurer_slow")
GILT_CRASH_POINTS = 0.02
LARGE_CLAIMS = 5
SLOW_MONTHS, SLOW_DELAY = 3, 3
TREND_MONTHS = 6
CASH_HEADROOM = 1.10  # the Investment agent holds 10% more than the three-month need, as the need moves month to month


@dataclass
class CapitalDesk:
    treaty: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_TREATY))
    step: str = "normal"
    calm_months: int = 0
    new_business_share: float = 1.0
    history: list[dict[str, Any]] = field(default_factory=list)  # one per month: own funds, SCR, ratio, flags
    checks: list[dict[str, Any]] = field(default_factory=list)  # the Finance agent's monthly capital check
    actions: list[dict[str, Any]] = field(default_factory=list)  # every action taken, with who signed
    reviews: list[dict[str, Any]] = field(default_factory=list)  # yearly reinsurance reviews
    treaties: list[dict[str, Any]] = field(default_factory=list)  # each treaty, from when
    notifications: list[dict[str, Any]] = field(default_factory=list)  # told to the regulator
    regulator_told: bool = False  # for the breach in progress
    liquidity_need_gbp: float = 0.0
    flags: set = field(default_factory=set)  # this month's one-off moves (left out of the trend)
    plant: dict[str, str] = field(default_factory=dict)  # validation only: {YYYY-MM: kind}
    shocks: list[dict[str, Any]] = field(default_factory=list)
    recoveries_owed: list[dict[str, Any]] = field(default_factory=list)  # a slow reinsurer's late payments
    turned_away: int = 0  # applications not taken while new business was slowed or stopped
    scales: dict[str, float] = field(default_factory=dict)  # the mortality multipliers this month's bands use

    def __post_init__(self):
        for m, k in self.plant.items():
            if k not in SHOCK_KINDS:
                raise ValueError(f"unknown shock {k!r} for {m}")

    def shock(self, month: str) -> str | None:
        return self.plant.get(month)

    def recoveries_delayed(self, month: str) -> bool:
        """A planted slow reinsurer: this month's recoveries are paid late."""
        for m, k in self.plant.items():
            if k == "reinsurer_slow" and 0 <= _months_between(m, month) < SLOW_MONTHS:
                return True
        return False


def _months_between(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def _add_months(ym: str, n: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7]) - 1 + n
    return f"{y + m // 12:04d}-{m % 12 + 1:02d}"


def months_to_review(today: str) -> int:
    """Months until the next yearly mortality review takes effect (the January valuation)."""
    return 13 - int(today[5:7])


def _gl(company, day, memo, lines, kind, ref, actor="finance"):
    if company.books is not None:
        company.books.post(day, memo, lines, f"{actor}.capital", actor, kind, ref)


# ---- what the valuation needs -------------------------------------------------------------------------------------
def value_inputs(company) -> dict[str, Any]:
    desk: CapitalDesk = company.capital
    from .agents.actuarial import expected_deaths_per_month
    basis = company.orchestrator.basis
    per_month = expected_deaths_per_month(company.in_force(), basis)
    scales = rules.revalue_scales(company.actual_deaths, company.expected_deaths, per_month,
                                  months_to_review(company.today))
    options = []
    if desk.treaty["quota_share"] < MAX_QUOTA_SHARE - 1e-9:  # what "reinsure more" on the ladder would do
        options.append(make_treaty(desk.treaty["quota_share"] + STEP_QUOTA_SHARE, desk.treaty.get("retention_gbp")))
    if company.today[5:7] == "12":  # the yearly reinsurance review: every option, and the treaty in force
        for t in [desk.treaty] + review_options():
            if t["id"] not in {o["id"] for o in options}:
                options.append(t)
    desk.scales = scales
    claims = [{"amount_gbp": c.get("amount_gbp", 0.0), "sum_assured": c.get("sum_assured", 0.0)}
              for c in company.claims.values() if c["status"] == "open"]
    return {"treaty": desk.treaty, "claims_outstanding": claims, "revalue_scales": scales, "treaty_options": options}


def ceded_shares(company, policies) -> dict[str, float]:
    return {p["policy_id"]: share(p["sum_assured"], company.capital.treaty) for p in policies}


# ---- the monthly check --------------------------------------------------------------------------------------------
def _trend(history: list[dict[str, Any]]) -> tuple[float, float]:
    """Median monthly change in own funds, and median monthly growth in the SCR, over recent ordinary months."""
    d_of, g_scr = [], []
    for a, b in zip(history, history[1:]):
        if b["flags"]:
            continue
        d_of.append(b["own_funds_gbp"] - a["own_funds_gbp"])
        if a["scr_gbp"]:
            g_scr.append(b["scr_gbp"] / a["scr_gbp"] - 1)
    d_of, g_scr = d_of[-TREND_MONTHS:], g_scr[-TREND_MONTHS:]
    return (statistics.median(d_of) if len(d_of) >= 3 else 0.0,
            max(0.0, statistics.median(g_scr)) if len(g_scr) >= 3 else 0.0)


def capital_month(company, act: dict[str, Any], fin: dict[str, Any] | None = None) -> dict[str, Any]:
    desk: CapitalDesk = company.capital
    month = company.today[:7]
    desk.history.append({"month": month, "own_funds_gbp": act["own_funds_gbp"], "scr_gbp": act["scr_gbp"],
                         "ratio": act["solvency_ratio"], "flags": sorted(desk.flags)})
    desk.flags = set()
    trend, growth = _trend(desk.history)
    ya = act.get("year_ahead") or {}
    claims_kept_month = ya.get("expected_claims_kept_year_gbp", 0.0) / 12
    costs_month = 0.0
    if company.payables is not None and company.payables.months:
        costs_month = sum(company.payables.months[-1].get("budget_gbp", {}).values())
    owed = 0.0
    if company.books is not None:
        owed = -company.books.balance("2100", "2110")
    owed += act.get("claims_outstanding_net_gbp", 0.0)
    more = None
    for o in act.get("options") or []:
        if o["treaty"]["quota_share"] > desk.treaty["quota_share"] + 1e-9 and o["treaty"].get("retention_gbp") == desk.treaty.get("retention_gbp") \
                and abs(o["treaty"]["quota_share"] - min(MAX_QUOTA_SHARE, desk.treaty["quota_share"] + STEP_QUOTA_SHARE)) < 1e-9:
            more = {**o, "keep_ratio": (1 - o["treaty"]["quota_share"]) / (1 - desk.treaty["quota_share"])}
            break
    cash = company.assets.get("cash", 0.0)  # the bank account and cash with the investment manager together
    inputs = {"task": "capital", "month": company.month_id, "valuation": {
                  k: act[k] for k in ("own_funds_gbp", "scr_gbp", "solvency_ratio", "revaluations")},
              "months_to_review": months_to_review(company.today), "trend_gbp": trend, "growth": growth,
              "claims_kept_month_gbp": claims_kept_month, "costs_month_gbp": costs_month, "claims_owed_gbp": owed,
              "rate_scr_gbp": act["scr_components_gbp"]["interest_rate"], "scales": desk.scales,
              "current_step": desk.step, "calm_months": desk.calm_months, "cash_gbp": cash,
              "regulator_told_this_breach": desk.regulator_told, "reinsure_more": more}
    res = company.orchestrator.run_agent(f"CAPITAL-{month}", "finance", inputs=inputs)
    out = res.output
    desk.calm_months = out["calm_months"]
    desk.liquidity_need_gbp = round(out["liquidity"]["need_gbp"] * CASH_HEADROOM, 2)
    rec = {"month": month, **{k: out[k] for k in ("ratio", "step_now", "step_by_ratio", "step_by_projection",
                                                 "proposed_step", "actions", "raise_capital_gbp", "projected_min",
                                                 "liquidity", "months_to_review", "trend_gbp", "growth")},
           "projection": out["projection"], "treaty": desk.treaty["id"], "review_id": None}
    if out["notify_regulator"]:
        _tell_regulator(company, act)
    if (act["solvency_ratio"] or 0) >= rules.THRESHOLDS["regulator"]:
        desk.regulator_told = False
    if res.needs_human:
        r = company._open_review("capital_step", f"CAPITAL-{month}", "finance", {**out, "treaty": desk.treaty})
        rec["review_id"] = r.review_id
    desk.checks.append(rec)
    if company.today[5:7] == "12":
        reinsurance_review(company, act, inputs)
    return out


def _tell_regulator(company, act) -> None:
    desk: CapitalDesk = company.capital
    note = {"date": company.today, "month": company.month_id, "solvency_ratio": act["solvency_ratio"],
            "own_funds_gbp": act["own_funds_gbp"], "scr_gbp": act["scr_gbp"], "step": desk.step}
    desk.notifications.append(note)
    desk.regulator_told = True
    company.ledger.append(case_id=f"CAPITAL-{company.today[:7]}", actor="finance", actor_type="agent",
                          event="regulator.notified", payload={**note, "why": "solvency ratio below 100% of the SCR"})
    company.ledger.append(case_id=f"CAPITAL-{company.today[:7]}", actor="Regulator (simulated)", actor_type="external",
                          event="regulator.acknowledged", payload={"asked_for": "a recovery plan within two months",
                                                                   "simulated": True})


# ---- signatures and actions ---------------------------------------------------------------------------------------
def decide_step(company, review, reviewer: str, approve: bool) -> None:
    p = review.proposal
    if review.gate == "capital_step":
        if approve:
            company._open_review("capital_step_board", review.subject_id, "finance", {**p, "cfo_signed_by": reviewer})
        return
    if approve:
        apply_step(company, p, reviewer)


def apply_step(company, p: dict[str, Any], signed_by: str) -> None:
    desk: CapitalDesk = company.capital
    old, new = desk.step, p["proposed_step"]
    desk.step, desk.calm_months = new, 0
    desk.new_business_share = rules.NEW_BUSINESS_SHARE[new]
    done = []
    for a in p["actions"]:
        if a == "reinsure_more" and desk.treaty["quota_share"] < MAX_QUOTA_SHARE - 1e-9:
            t = make_treaty(desk.treaty["quota_share"] + STEP_QUOTA_SHARE, desk.treaty.get("retention_gbp"))
            moved = change_treaty(company, t, f"capital ladder: {rules.STEP_TEXT[new]}", signed_by)
            done.append({"action": a, "detail": f"{t['id']} (paid the reinsurer £{moved:,.2f} of reserves)"})
        elif a == "raise_capital" and p.get("raise_capital_gbp"):
            raise_capital(company, p["raise_capital_gbp"], signed_by)
            done.append({"action": a, "detail": f"£{p['raise_capital_gbp']:,.0f} paid in by the owners (simulated)"})
        elif a in ("slow_new_business", "stop_new_business", "resume_new_business"):
            done.append({"action": a, "detail": f"new business at {desk.new_business_share:.0%} of applicants"})
        elif a == "capital_plan":
            done.append({"action": a, "detail": "capital plan written: projection, options and actions on the record"})
        elif a == "notify_regulator":
            done.append({"action": a, "detail": "told on the day the ratio fell below 100%"})
    rec = {"date": company.today, "from": old, "to": new, "actions": done, "cfo": p.get("cfo_signed_by"),
           "board": signed_by, "proposed": p["month"]}
    desk.actions.append(rec)
    company.ledger.append(case_id=f"CAPITAL-{p['month'][1:]}", actor="orchestrator", actor_type="system",
                          event="capital.step_changed", payload=rec)


def change_treaty(company, treaty: dict[str, Any], why: str, signed_by: str) -> float:
    """The new treaty covers the whole book from today. The company pays the reinsurer its extra share of the
    reserves (or is paid back) at the last valuation. Returns what was paid (negative if received)."""
    desk: CapitalDesk = company.capital
    from .agents.actuarial import _Gross  # the same per-policy reserves as the valuation
    pols = company.in_force()
    g = _Gross(pols, company.curve, company.orchestrator.basis, dict(company.assets))
    old_keep = [1 - share(p["sum_assured"], desk.treaty) for p in pols]
    new_keep = [1 - share(p["sum_assured"], treaty) for p in pols]
    moved = round(sum(r * (a - b) for r, a, b in zip(g.r0, old_keep, new_keep)), 2)
    before = desk.treaty
    desk.treaty = dict(treaty)
    desk.treaties.append({"from": company.today, "treaty": dict(treaty), "why": why, "signed_by": signed_by,
                          "transfer_gbp": moved})
    desk.flags.add("treaty_change")
    company.assets["cash"] = round(company.assets["cash"] - moved, 2)
    _gl(company, company.today, f"Reinsurance: in-force share moved to {treaty['id']}", [("4120", moved), ("1010", -moved)],
        "treaty_transfer", f"TREATY-{company.today[:7]}")
    company.ledger.append(case_id=f"TREATY-{company.today[:7]}", actor="orchestrator", actor_type="system",
                          event="reinsurance.treaty_changed",
                          payload={"from": before["id"], "to": treaty["id"], "transfer_gbp": moved, "why": why,
                                   "signed_by": signed_by})
    return moved


def raise_capital(company, amount: float, signed_by: str) -> None:
    desk: CapitalDesk = company.capital
    company.assets["cash"] = round(company.assets["cash"] + amount, 2)
    desk.flags.add("capital_raised")
    _gl(company, company.today, "New share capital paid in (recovery plan)", [("1010", amount), ("3000", -amount)],
        "capital_raised", f"CAPITAL-{company.today[:7]}")
    company.ledger.append(case_id=f"CAPITAL-{company.today[:7]}", actor="Owners (simulated)", actor_type="simulated_human",
                          event="capital.raised", payload={"amount_gbp": amount, "board_signed_by": signed_by})


# ---- the yearly reinsurance review --------------------------------------------------------------------------------
def reinsurance_review(company, act: dict[str, Any], cap_inputs: dict[str, Any]) -> dict[str, Any]:
    desk: CapitalDesk = company.capital
    month = company.today[:7]
    names = {t["id"] for t in review_options()} | {desk.treaty["id"]}
    options = [o for o in act.get("options") or [] if o["treaty"]["id"] in names]
    if not options:
        return {}
    res = company.orchestrator.run_agent(f"REINSURANCE-{month[:4]}", "finance", inputs={
        "task": "reinsurance_review", "month": company.month_id, "treaty": desk.treaty, "options": options,
        **{k: cap_inputs[k] for k in ("months_to_review", "trend_gbp", "growth", "claims_kept_month_gbp",
                                      "rate_scr_gbp", "scales")}})
    out = res.output
    r = company._open_review("reinsurance_choice", f"REINSURANCE-{month[:4]}", "finance", out)
    desk.reviews.append({"year": int(month[:4]) + 1, "month": month, "current": out["current"],
                         "chosen": out["chosen"]["id"], "changed": out["changed"], "options": out["options"],
                         "rule": out["rule"], "review_id": r.review_id, "signed": None})
    return out


def decide_reinsurance(company, review, reviewer: str, approve: bool) -> None:
    desk: CapitalDesk = company.capital
    p = review.proposal
    if review.gate == "reinsurance_choice":
        if approve:
            company._open_review("reinsurance_choice_cfo", review.subject_id, "finance",
                                 {**p, "actuary_signed_by": reviewer})
        return
    rec = next((x for x in desk.reviews if x["month"] == p["month"][1:]), None)
    if rec is not None:
        rec["signed"] = {"chief_actuary": p.get("actuary_signed_by"), "cfo": reviewer, "approved": approve}
    if not approve:
        return
    changed = p["chosen"]["id"] != desk.treaty["id"]
    company.ledger.append(case_id=review.subject_id, actor="orchestrator", actor_type="system", event="reinsurance.decided",
                          payload={"treaty": p["chosen"]["id"], "changed": changed, "chief_actuary": p.get("actuary_signed_by"),
                                   "cfo": reviewer})
    if changed:
        change_treaty(company, p["chosen"], "yearly reinsurance review", reviewer)


# ---- planted shocks (validation only) -----------------------------------------------------------------------------
def shock_curve(company, curve: dict[int, float]) -> dict[int, float]:
    """Gilt crash: from its month on, every yield is 2 points higher."""
    desk: CapitalDesk = company.capital
    month = company.today[:7]
    crashes = [m for m, k in desk.plant.items() if k == "gilt_crash" and m <= month]
    if not crashes:
        return curve
    if month in crashes:
        desk.flags.add("shock")
        desk.shocks.append({"month": month, "kind": "gilt_crash", "detail": f"yields up {GILT_CRASH_POINTS * 100:.0f} points"})
    return {t: y + GILT_CRASH_POINTS * len(crashes) for t, y in curve.items()}


def large_claims(company) -> list[str]:
    """Large claims: the five largest policies in force (synthetic people only) die this month."""
    desk: CapitalDesk = company.capital
    month = company.today[:7]
    if desk.plant.get(month) != "large_claims":
        return []
    pols = sorted((p for p in company.in_force() if not p.get("visitor")), key=lambda p: -p["sum_assured"])[:LARGE_CLAIMS]
    desk.flags.add("shock")
    desk.shocks.append({"month": month, "kind": "large_claims",
                        "detail": f"{len(pols)} deaths, £{sum(p['sum_assured'] for p in pols):,.0f} cover"})
    return [p["policy_id"] for p in pols]


def hold_recoveries(company, amount: float) -> float:
    """A slow reinsurer: this month's recoveries are owed, not paid. Returns the amount held."""
    desk: CapitalDesk = company.capital
    month = company.today[:7]
    if desk.plant.get(month) == "reinsurer_slow":
        desk.flags.add("shock")
        desk.shocks.append({"month": month, "kind": "reinsurer_slow",
                            "detail": f"recoveries for {SLOW_MONTHS} months paid {SLOW_DELAY} months late"})
    if not amount or not desk.recoveries_delayed(month):
        return 0.0
    desk.recoveries_owed.append({"month": month, "amount_gbp": round(amount, 2), "due": _add_months(month, SLOW_DELAY),
                                 "paid": None})
    return round(amount, 2)


def recoveries_due(company) -> list[dict[str, Any]]:
    month = company.today[:7]
    return [r for r in company.capital.recoveries_owed if r["paid"] is None and r["due"] <= month]


def score_shocks(company) -> list[dict[str, Any]]:
    """Validation: for each planted shock, where the ratio went and what the ladder and the cash rule did."""
    desk: CapitalDesk = company.capital
    by_month = {c["month"]: c for c in desk.checks}
    out = []
    for s in desk.shocks:
        c = by_month.get(s["month"], {})
        expected = rules.rule_step(c.get("ratio"), (c.get("projected_min") or {}).get("base"))[2]
        nxt = [a for a in desk.actions if a["proposed"][1:] >= s["month"]][:1]
        right_step = (c.get("proposed_step") or c.get("step_now")) == rules.worse(expected, c.get("step_now", "normal")) \
            if rules.STEPS.index(expected) >= rules.STEPS.index(c.get("step_now", "normal")) else True
        out.append({**s, "ratio": c.get("ratio"), "projected_min_base": (c.get("projected_min") or {}).get("base"),
                    "step_before": c.get("step_now"), "step_rules_call_for": expected,
                    "step_proposed": c.get("proposed_step"), "right_step": bool(right_step),
                    "cash_met": (c.get("liquidity") or {}).get("met"),
                    "owed_by_reinsurer_gbp": sum(r["amount_gbp"] for r in desk.recoveries_owed) if s["kind"] == "reinsurer_slow" else None,
                    "action_taken": nxt[0]["to"] if nxt else None})
    return out

