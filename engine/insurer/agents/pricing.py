"""Pricing Agent: turns the underwriting result into a premium.

The rating basis is ILLUSTRATIVE ONLY (a Gompertz mortality curve, a flat
interest rate and a flat loading). It is not an approved actuarial basis.

Sex is deliberately not a rating factor: UK law requires gender-neutral
insurance pricing.
"""

from __future__ import annotations

import math

from ..schema import Case
from .base import Agent, AgentContext

BASIS = {
    "id": "ILLUSTRATIVE-BASIS-0.1",
    "gompertz_a": 0.000005,  # roughly insured-lives level, illustrative
    "gompertz_b": 0.095,
    "smoker_factor": 1.8,
    "interest": 0.03,
    "loading": 1.35,  # expenses, reinsurance and profit
    "mortality_scale": 1.0,  # changed only by a basis update the Chief Actuary signs
}


# Alternative starting basis grounded in open data: the ONS England life table
# 2023-25, averaged over men and women (pricing must be gender-neutral), with
# non-smoker rates backed out using an assumed 13% smoker share. `selection`
# is an insured-lives discount; it is 1.0 (none) because the simulated
# applicants are census-shaped, not healthier than average. The yearly basis
# review corrects the level from experience.
ONS_BASIS = {
    "id": "ONS-2023-25",
    "table": "ons_unisex",
    "selection": 1.0,
    "smoker_share": 0.13,
    "smoker_factor": 1.8,
    "interest": 0.03,
    "loading": 1.35,
    "mortality_scale": 1.0,
}


# Standard-lives basis (David, 18 Dec 2026): the same ONS table, but priced
# for people who pass underwriting at standard rates rather than for the
# whole population. `selection` and `smoker_factor` come from the published
# study in standard_lives.py (open data only; it never sees true health or
# simulated deaths). Signed by the Chief Actuary (simulated) before use.
STANDARD_LIVES_BASIS = {
    "id": "ONS-2023-25-STD",
    "table": "ons_unisex",
    "selection": 0.89,
    "smoker_share": 0.13,
    "smoker_factor": 2.51,
    "interest": 0.03,
    "loading": 1.35,
    "mortality_scale": 1.0,
    "study": "insurer/agents/standard_lives.py (60,000 census-shaped applicants, seed 42)",
}

# Buyer-mix basis (section 1 of the build plan, approved 18 Dec 2026): the same
# standard-lives study, but on people shaped like UK life-cover holders (older,
# less deprived; FCA Financial Lives 2024) instead of the whole population.
# The simulated world sends applicants with the same mix, so the price and the
# claims it meets rest on the same evidence.
BUYER_BASIS = {
    **STANDARD_LIVES_BASIS,
    "id": "ONS-2023-25-BUY",
    "selection": 0.84,
    "smoker_factor": 2.51,
    "study": "insurer/agents/standard_lives.py (60,000 applicants shaped like FCA Financial Lives 2024 life-cover holders, seed 42)",
}

BASES = {"illustrative": BASIS, "ons": ONS_BASIS, "ons-standard": STANDARD_LIVES_BASIS, "ons-buyers": BUYER_BASIS}


def mortality(age: float, multiplier: float, smoker: bool, basis: dict | None = None) -> float:
    b = basis or BASIS
    if b.get("table") == "ons_unisex":
        from ..data import qx
        a = int(age)
        pop = (qx("M", a) + qx("F", a)) / 2
        ns = pop * b["selection"] / (1 + b["smoker_share"] * (b["smoker_factor"] - 1))
        q = ns * b.get("mortality_scale", 1.0)
    else:
        q = b["gompertz_a"] * math.exp(b["gompertz_b"] * age) * b.get("mortality_scale", 1.0)
    q *= multiplier * (b["smoker_factor"] if smoker else 1.0)
    return min(q, 1.0)


def annual_premium(age: int, term: int, sum_assured: int, multiplier: float, smoker: bool,
                   basis: dict | None = None) -> float:
    b = basis or BASIS
    v = 1 / (1 + b["interest"])
    alive, pv_claims, pv_annuity = 1.0, 0.0, 0.0
    for t in range(term):
        q = mortality(age + t, multiplier, smoker, b)
        pv_annuity += alive * v**t
        pv_claims += alive * q * v ** (t + 1) * sum_assured
        alive *= 1 - q
    return pv_claims / pv_annuity * b["loading"]


class PricingAgent(Agent):
    name = "pricing"
    version = "0.2.0"
    owner = "SMF20 Chief Actuary"

    def run(self, case: Case, ctx: AgentContext):
        uw = case.artefacts["underwriting"]
        age = case.artefacts["sales"]["age_next_birthday"]
        basis = ctx.inputs.get("basis") or BASIS
        annual = annual_premium(age, case.cover.term_years, case.cover.sum_assured,
                                uw["rating_multiplier"], uw["smoker"], basis)
        monthly = max(round(annual / 12, 2), 5.00)  # minimum premium £5 a month
        output = {
            "quote_id": f"Q-{case.case_id}",
            "monthly_premium_gbp": monthly,
            "basis": basis["id"],
            "valid_days": 30,
        }
        reasons = [f"AGE_NEXT_BIRTHDAY_{age}", f"RATING_x{uw['rating_multiplier']}",
                   "SMOKER_RATES" if uw["smoker"] else "NON_SMOKER_RATES", f"BASIS_{basis['id']}"]
        return self.result(output, reasons)
