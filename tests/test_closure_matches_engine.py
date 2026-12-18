"""The website's closure rules use the engine's numbers: two missed Direct Debits in a row lapse a policy
(Finance agent), and the cancellation window is 30 days from the start (Onboarding agent)."""

import json
import pathlib
import subprocess
from datetime import date, timedelta

from insurer.agents.finance import LAPSE_AFTER_MISSED

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_lapse_rule_and_cancellation_window_match_engine():
    script = ("const C=require('./site/js/closure.js');const O=require('./site/js/onboarding.js');"
              "console.log(JSON.stringify({lapse:C.LAPSE_AFTER_MISSED,window:O.policyDates('2027-03-01',25).cancellation_window_ends}))")
    out = json.loads(subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    assert out["lapse"] == LAPSE_AFTER_MISSED
    assert out["window"] == (date(2027, 3, 1) + timedelta(days=30)).isoformat()
