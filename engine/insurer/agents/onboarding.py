"""Onboarding and Policy Admin Agent: identity and sanctions checks, then issues the policy.

Phase 0 uses a fake sanctions list so the check can be tested. No real
identity or sanctions service is called.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..schema import Case
from .base import Agent, AgentContext

FAKE_SANCTIONS_LIST = frozenset({("TEST", "SANCTIONED")})


class OnboardingAgent(Agent):
    name = "onboarding"
    version = "0.1.0"
    owner = "SMF24 Chief Operations"

    def run(self, case: Case, ctx: AgentContext):
        a = case.applicant
        if (a.first_name.upper(), a.last_name.upper()) in FAKE_SANCTIONS_LIST:
            return self.result({"issued": False}, ["SANCTIONS_MATCH"])
        start = date.fromisoformat(ctx.today)
        try:
            end = start.replace(year=start.year + case.cover.term_years)
        except ValueError:  # started on 29 February
            end = start.replace(year=start.year + case.cover.term_years, day=28)
        output = {
            "issued": True,
            "policy_id": f"P-{case.case_id}",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "cancellation_window_ends": (start + timedelta(days=30)).isoformat(),
            "monthly_premium_gbp": case.artefacts["pricing"]["monthly_premium_gbp"],
        }
        return self.result(output, ["ID_CHECK_PASSED_SYNTHETIC", "SANCTIONS_CLEAR_SYNTHETIC"])
