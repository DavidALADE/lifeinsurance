"""The website's prices must equal the simulated company's Pricing agent to the penny.

Needs the engine on PYTHONPATH (github.com/DavidALADE/Claud_works) and Node.js.
"""

import json
import subprocess
from pathlib import Path

from insurer.agents.pricing import annual_premium
from insurer.orchestrator import Orchestrator

import scripts.build_basis as build_basis

ROOT = Path(__file__).resolve().parents[1]


def engine_monthly(age, term, sum_assured, smoker):
    return max(round(annual_premium(age, term, sum_assured, 1.0, smoker, Orchestrator().basis) / 12, 2), 5.00)


def test_published_basis_is_current():
    published = json.loads((ROOT / "site" / "data" / "rating-basis.json").read_text())
    assert published == json.loads(json.dumps(build_basis.build())), \
        "site/data/rating-basis.json is out of date: run scripts/build_basis.py"


def test_website_prices_match_engine():
    cases = [[age, term, sa, smoker]
             for age in range(19, 67, 4)
             for term in (5, 10, 20, 30, 40) if age + term <= 81
             for sa in (10_000, 125_000, 500_000, 2_000_000)
             for smoker in (False, True)]
    out = subprocess.run(["node", str(ROOT / "tests" / "rating_cli.js")], input=json.dumps(cases),
                         capture_output=True, text=True, check=True).stdout
    web = json.loads(out)
    assert len(web) == len(cases)
    for (age, term, sa, smoker), price in zip(cases, web):
        assert abs(price - engine_monthly(age, term, sa, smoker)) < 0.011, (age, term, sa, smoker)
