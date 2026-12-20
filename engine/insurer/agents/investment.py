"""Investment Agent: keeps assets matched to the policy liabilities, inside the mandate.

Assets are three buckets of UK gilts (representative maturities 3, 10 and 20
years) plus cash. Income comes from the month's Bank of England gilt spot
curve when one is given (the full simulation), otherwise from fixed
ILLUSTRATIVE yields. Market value changes are applied by the simulated world.

Mandate (owned by the Chief Investment Officer): UK gilts and cash only; cash
between the mandate's minimum and maximum weight; gilt buckets weighted to the
liability profile. Any proposed allocation outside the mandate waits for the CIO.
"""

from __future__ import annotations

from ..limits import LIMITS
from .base import Agent, AgentContext

YIELDS = {"cash": 0.035, "gilts_short": 0.040, "gilts_medium": 0.043, "gilts_long": 0.046}  # illustrative, annual
MATURITY = {"cash": 1, "gilts_short": 3, "gilts_medium": 10, "gilts_long": 20}  # years
TARGET_CASH = 0.05
BUCKETS = ("gilts_short", "gilts_medium", "gilts_long")


class InvestmentAgent(Agent):
    name = "investment"
    version = "1.1.0"
    owner = "Chief Investment Officer (SMF executive)"

    def run(self, case, ctx: AgentContext):
        assets: dict[str, float] = ctx.inputs["assets"]
        profile: dict[str, float] = ctx.inputs["liability_profile"]  # weights by bucket, sum to 1
        override = ctx.inputs.get("override_weights")  # a human or test can propose other weights
        curve = ctx.inputs.get("curve")
        yields = {k: curve[MATURITY[k]] for k in YIELDS} if curve else dict(YIELDS)
        total = sum(assets.values())
        income = {k: round(v * ((1 + yields[k]) ** (1 / 12) - 1), 2) for k, v in assets.items()}
        total_after_income = total + sum(income.values())
        psum = sum(profile.values()) or 1.0
        # Section 19: keep at least three months of claims and costs in cash. Above the mandate's maximum (after a
        # run of large claims) the proposal waits for the Chief Investment Officer, like any other.
        min_cash = ctx.inputs.get("min_cash_gbp", 0.0)
        cash_w = TARGET_CASH
        if min_cash and total_after_income > 0:
            cash_w = max(TARGET_CASH, min_cash / total_after_income)
        weights = override or {"cash": cash_w,
                               **{b: (1 - cash_w) * profile.get(b, 0) / psum for b in BUCKETS}}
        target = {k: round(total_after_income * weights.get(k, 0), 2) for k in YIELDS}
        held = {k: assets.get(k, 0) + income[k] for k in YIELDS}
        trades = {k: round(target[k] - held[k], 2) for k in YIELDS if abs(target[k] - held[k]) >= 1}
        reasons = [f"INCOME_GBP_{round(sum(income.values()))}"] + (["CASH_RAISED_FOR_3_MONTHS"] if cash_w > TARGET_CASH else [])
        breaches = []
        if not LIMITS.min_cash_weight <= weights.get("cash", 0) <= LIMITS.max_cash_weight:
            breaches.append("CASH_WEIGHT_OUTSIDE_MANDATE")
        if set(weights) - set(YIELDS):
            breaches.append("ASSET_CLASS_NOT_IN_MANDATE")
        out = {"income_gbp": income, "target_gbp": target, "trades_gbp": trades,
               "weights": {k: round(v, 4) for k, v in weights.items()},
               "yields": {k: round(v, 5) for k, v in yields.items()},
               "yield_source": "boe_gilt_curve" if curve else "illustrative"}
        if breaches:
            return self.result(out, reasons + breaches, needs_human="investment_outside_mandate")
        return self.result(out, reasons + ["WITHIN_MANDATE", "LIABILITY_MATCHED"])
