"""The website's onboarding must issue policies exactly as the engine's Onboarding agent does.

Checks policy dates (including a 29 February start), the 30-day cancellation
window, the simulated sanctions check, and that both use the same version and
the same fake sanctions list.
"""

import json
import random
import subprocess
from datetime import date, timedelta
from pathlib import Path

from insurer.agents.base import AgentContext
from insurer.agents.onboarding import FAKE_SANCTIONS_LIST, OnboardingAgent
from insurer.schema import Applicant, Case, CoverRequest

ROOT = Path(__file__).resolve().parents[1]


def engine(c):
    applicant = Applicant(applicant_id="A1", first_name=c["first_name"], last_name=c["last_name"], date_of_birth="1990-01-01",
                          postcode="LS1 4AP", occupation_class=1, email="sam@example.com")
    case = Case(case_id="C1", applicant=applicant, cover=CoverRequest(sum_assured=250000, term_years=c["term"]),
                artefacts={"pricing": {"monthly_premium_gbp": 30.77}})
    out = OnboardingAgent().run(case, AgentContext(vault=None, today=c["start"], inputs={}))
    o = out.output
    if not o["issued"]:
        return {"issued": False, "reasons": list(out.reasons)}
    return {"issued": True, "reasons": list(out.reasons), "start_date": o["start_date"], "end_date": o["end_date"],
            "cancellation_window_ends": o["cancellation_window_ends"]}


def website(cases):
    out = subprocess.run(["node", str(ROOT / "tests" / "onboarding_cli.js")], input=json.dumps(cases),
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def cases():
    rng = random.Random(4)
    fixed = ["2028-02-29", "2027-02-28", "2027-12-31", "2027-01-31", "2027-03-01"]
    starts = fixed + [(date(2027, 1, 1) + timedelta(days=rng.randrange(3 * 366))).isoformat() for _ in range(400)]
    names = [("Sam", "Example"), ("TEST", "SANCTIONED"), ("test", "sanctioned"), ("Test", "Sanctions")]
    return [{"start": s, "term": rng.randint(5, 40), "first_name": names[i % 4][0], "last_name": names[i % 4][1]}
            for i, s in enumerate(starts)]


def test_onboarding_matches_engine():
    cs = cases()
    web = website(cs)
    assert web["version"] == OnboardingAgent.version
    assert [tuple(n) for n in web["sanctions"]] == sorted(FAKE_SANCTIONS_LIST)
    for c, w in zip(cs, web["results"]):
        e = engine(c)
        assert w["issued"] == e["issued"], c
        assert w["reasons"] == e["reasons"], c
        if e["issued"]:
            assert (w["start_date"], w["end_date"], w["cancellation_window_ends"]) == \
                (e["start_date"], e["end_date"], e["cancellation_window_ends"]), c


def test_leap_day_starts():
    cs = [{"start": "2028-02-29", "term": t, "first_name": "Sam", "last_name": "Example"} for t in range(5, 41)]
    for c, w in zip(cs, website(cs)["results"]):
        assert w["end_date"] == engine(c)["end_date"], c
    assert website(cs[:1])["results"][0]["end_date"] == "2033-02-28"
    assert website([{**cs[0], "term": 8}])["results"][0]["end_date"] == "2036-02-29"
