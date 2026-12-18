"""Sales and Advice Agent: checks the request fits the product and records demands and needs."""

from __future__ import annotations

from datetime import date

from ..limits import LIMITS
from ..schema import Case
from .base import Agent, AgentContext


def age_on(dob: str, on: str) -> int:
    b, d = date.fromisoformat(dob), date.fromisoformat(on)
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


class SalesAgent(Agent):
    name = "sales"
    version = "0.1.0"
    owner = "SMF1 Chief Executive"

    def run(self, case: Case, ctx: AgentContext):
        age = age_on(case.applicant.date_of_birth, ctx.today)
        c = case.cover
        problems = []
        if c.product != "level_term_life":
            problems.append("PRODUCT_NOT_OFFERED")
        if not LIMITS.min_entry_age <= age <= LIMITS.max_entry_age:
            problems.append("ENTRY_AGE_OUT_OF_RANGE")
        if not LIMITS.min_term_years <= c.term_years <= LIMITS.max_term_years:
            problems.append("TERM_OUT_OF_RANGE")
        if age + c.term_years > LIMITS.max_expiry_age:
            problems.append("EXPIRY_AGE_TOO_HIGH")
        if not 10_000 <= c.sum_assured <= LIMITS.max_sum_assured:
            problems.append("SUM_ASSURED_OUT_OF_RANGE")

        output = {
            "eligible": not problems,
            "age_next_birthday": age + 1,
            "demands_and_needs": (
                f"You asked for £{c.sum_assured:,} of level term life cover for {c.term_years} years. "
                "This pays a fixed lump sum if you die during the term. It has no cash value, "
                "and pays nothing if you are alive at the end."
            ),
        }
        return self.result(output, problems or ["ELIGIBLE"])
