"""Actuarial and Reserving Agent: reserves, capital, solvency ratio and experience.

SIMPLIFIED, for the simulation only:

* Reserves: for each policy, the value of future claims less future premiums
  on the company's pricing mortality basis, floored at zero. Discounted on the
  month's Bank of England gilt spot curve when one is given (otherwise the
  basis's flat 3%).
* Capital requirement (SCR), an echo of the Solvency UK standard formula:
      mortality     rise in reserves if mortality is 15% higher for the rest of the term
      catastrophe   0.15% of the net sum at risk
      interest      worst fall in own funds if the whole curve moves up or down by 1 point
      operational   3% of reserves
  Mortality and catastrophe partly diversify (square root of sum of squares);
  the others are added.
* Claims notified but not yet settled are reserved at the amount proposed, net of reinsurance (section 18: a
  claim over £250,000 waits for a second signature).
* Own funds: assets less reserves, risk margin and what else the company owes (claims agreed but unpaid,
  suspense, overpayments: from the general ledger, section 17).
* Risk margin: 4% cost of capital on the non-market SCR, held for an average
  of half the remaining term.
* Experience: actual deaths against those the pricing basis expected.

Basis review (decided by David, 18 Dec 2026): once a simulated year, the agent
proposes a new mortality scale for the basis from actual-versus-expected
deaths since the last change, blended with the old basis by a published
credibility weight:

    Z = min(1, sqrt(expected deaths / 100))
    proposed scale = old scale x (Z x A/E + (1 - Z)), limited to between half and double

The proposal changes nothing until the Chief Actuary signs the basis_change
gate. Existing policies keep their premiums (they are guaranteed); new quotes
and reserves use the signed basis.

The pricing basis is the company's own assumption. The simulated world uses
ONS and NHANES-based death rates, so experience analysis shows how good the
basis is.
"""

from __future__ import annotations

import math

from .base import Agent, AgentContext
from .finance import TREATY
from .pricing import BASIS, mortality

MORTALITY_SHOCK = 0.15
CAT_SHOCK = 0.0015
RATE_SHIFT = 0.01
OP_RISK = 0.03
COST_OF_CAPITAL = 0.04
ASSET_DURATION = {"cash": 0.0, "gilts_short": 3.0, "gilts_medium": 10.0, "gilts_long": 20.0}


CREDIBILITY_DEATHS = 100
MAX_STEP = 2.0


def propose_scale(old: float, actual: int, expected: float) -> tuple[float, float]:
    """Returns (proposed mortality scale, credibility weight)."""
    if expected <= 0:
        return old, 0.0
    z = min(1.0, math.sqrt(expected / CREDIBILITY_DEATHS))
    factor = z * actual / expected + (1 - z)
    factor = min(MAX_STEP, max(1 / MAX_STEP, factor))
    return round(old * factor, 4), round(z, 4)


def _discount(curve: dict[int, float] | None, t: float, shift: float = 0.0) -> float:
    if curve is None:
        return (1 + BASIS["interest"] + shift) ** -t
    from ..sim.markets import interpolate
    return math.exp(-(interpolate(curve, max(t, 1)) + shift) * t)


class _Valuer:
    """Caches claim and premium value factors per (age, years left, rating, smoker)."""

    def __init__(self, curve, shock=0.0, shift=0.0, basis=None):
        self.curve, self.shock, self.shift, self.basis = curve, shock, shift, basis
        self.v = [_discount(curve, t, shift) for t in range(0, 42)]
        self.cache: dict[tuple, tuple[float, float]] = {}

    def factors(self, age: int, n: int, mult: float, smoker: bool) -> tuple[float, float]:
        key = (age, n, mult, smoker)
        if key not in self.cache:
            alive, a, ann = 1.0, 0.0, 0.0
            for t in range(n):
                q = min(1.0, mortality(age + t, mult, smoker, self.basis) * (1 + self.shock))
                ann += alive * self.v[t]
                a += alive * q * self.v[t + 1]
                alive *= 1 - q
            self.cache[key] = (a, ann)
        return self.cache[key]

    def reserve(self, p: dict) -> float:
        age = p["age_next_birthday"] + p["months_in_force"] // 12
        n = max(p["term_years"] - p["months_in_force"] // 12, 0)
        a, ann = self.factors(age, n, p["rating_multiplier"], p["smoker"])
        return max(0.0, p["sum_assured"] * a - p["monthly_premium_gbp"] * 12 * ann)


def policy_reserve(p: dict, shock: float = 0.0, curve=None) -> float:
    return _Valuer(curve, shock).reserve(p)


def expected_deaths_per_month(policies, basis=None) -> float:
    return sum(mortality(p["age_next_birthday"] + p["months_in_force"] // 12, p["rating_multiplier"], p["smoker"],
                         basis) for p in policies) / 12


class ActuarialAgent(Agent):
    name = "actuarial"
    version = "2.3.0"
    owner = "SMF20 Chief Actuary"

    def run(self, case, ctx: AgentContext):
        if ctx.inputs.get("task") == "basis_review":
            return self.basis_review(ctx)
        return self.valuation(ctx)

    def basis_review(self, ctx: AgentContext):
        basis = ctx.inputs["basis"]
        exp = ctx.inputs["experience"]
        actual, expected = exp["actual_deaths"], exp["expected_deaths"]
        old = basis.get("mortality_scale", 1.0)
        new, z = propose_scale(old, actual, expected)
        out = {"current_basis": basis["id"], "current_scale": old, "proposed_scale": new,
               "credibility": z, "actual_deaths": actual, "expected_deaths": round(expected, 2),
               "actual_to_expected": round(actual / expected, 3) if expected else None}
        if abs(new - old) / old < 0.05:
            return self.result({**out, "change_proposed": False}, ["BASIS_WITHIN_5PCT_NO_CHANGE"])
        out["change_proposed"] = True
        out["proposed_basis"] = {**basis, "mortality_scale": new,
                                 "id": f"{basis['id'].split('+')[0]}+MS{new:.4f}"}
        return self.result(out, [f"PROPOSE_MORTALITY_SCALE_{old}_TO_{new}", f"CREDIBILITY_{z}"],
                           needs_human="basis_change")

    def valuation(self, ctx: AgentContext):
        policies = ctx.inputs["policies"]
        assets_by = ctx.inputs.get("assets") or {"cash": ctx.inputs["assets_gbp"]}
        curve = ctx.inputs.get("curve")
        exp = ctx.inputs.get("experience", {})
        basis = ctx.inputs.get("basis") or BASIS
        net = 1 - TREATY["ceded_share"]
        # to the penny, as the general ledger holds them (section 17)
        assets = round(sum(round(v, 2) for v in assets_by.values()), 2)
        other = ctx.inputs.get("other_liabilities_gbp", 0.0)

        def total(**kw):
            v = _Valuer(curve, basis=basis, **kw)
            return sum(v.reserve(p) for p in policies) * net

        # Claims notified but not yet settled (waiting for a signature), at the amount proposed, net of reinsurance.
        outstanding = ctx.inputs.get("claims_outstanding_gbp", 0.0) * net
        reserves = total() + outstanding
        scr_mort = total(shock=MORTALITY_SHOCK) + outstanding - reserves
        scr_cat = CAT_SHOCK * sum(p["sum_assured"] for p in policies) * net
        rate_moves = []
        for s in (RATE_SHIFT, -RATE_SHIFT):
            d_assets = -sum(v * ASSET_DURATION.get(k, 0) * s for k, v in assets_by.items())
            d_reserves = total(shift=s) + outstanding - reserves
            rate_moves.append(max(0.0, -(d_assets - d_reserves)))
        scr_rate = max(rate_moves)
        scr_op = OP_RISK * reserves
        non_market = math.sqrt(scr_mort ** 2 + scr_cat ** 2)
        scr = non_market + scr_rate + scr_op
        avg_left = (sum(p["term_years"] - p["months_in_force"] / 12 for p in policies) / len(policies)
                    if policies else 0)
        risk_margin = COST_OF_CAPITAL * (non_market + scr_op) * avg_left / 2
        own_funds = round(assets - round(reserves, 2) - round(risk_margin, 2) - other, 2)
        ratio = own_funds / scr if scr else None
        actual, expected = exp.get("actual_deaths", 0), exp.get("expected_deaths", 0.0)
        out = {
            "policies": len(policies),
            "reserves_net_gbp": round(reserves, 2),
            "claims_outstanding_net_gbp": round(outstanding, 2),
            "risk_margin_gbp": round(risk_margin, 2),
            "scr_gbp": round(scr, 2),
            "scr_components_gbp": {"mortality": round(scr_mort, 2), "catastrophe": round(scr_cat, 2),
                                   "interest_rate": round(scr_rate, 2), "operational": round(scr_op, 2)},
            "assets_gbp": round(assets, 2),
            "other_liabilities_gbp": round(other, 2),
            "own_funds_gbp": round(own_funds, 2),
            "solvency_ratio": round(ratio, 3) if ratio is not None else None,
            "discount": "boe_gilt_curve" if curve else "flat_basis_rate",
            "experience": {"actual_deaths": actual, "expected_deaths": round(expected, 2),
                           "actual_to_expected": round(actual / expected, 3) if expected else None},
            "basis": basis["id"],
        }
        reasons = ["RESERVES_PROSPECTIVE_PRICING_BASIS", "SCR_SIMPLIFIED_STANDARD_FORMULA",
                   "DISCOUNT_BOE_CURVE" if curve else "DISCOUNT_FLAT"]
        if expected >= 10 and actual / expected > 1.2:
            reasons.append("EXPERIENCE_WORSE_THAN_BASIS")
        return self.result(out, reasons)
