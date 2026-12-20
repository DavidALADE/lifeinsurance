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


def test_failed_payment_reasons_match_the_engines_bank():
    """Section 13: the website's reasons for a failed Direct Debit are the engine's Bacs codes, and a cancelled
    instruction or closed account stops later collections, as in the engine's simulated bank."""
    from insurer.sim.bank import REASON_CODES
    script = ("const C=require('./site/js/closure.js');"
              "const r={status:'in_force',monthly_premium:30,end_date:'2052-01-01',direct_debit:{payment_day:1,first_collection:'2027-01-01'}};"
              "const ev=C.runTo(r,'2027-03-01',{miss_next:true,fail_reason:'1'});"
              "console.log(JSON.stringify({codes:C.REASON_CODES,ev:ev.map(e=>[e.type,e.code||null]),hist:r.payments.history,status:r.status}))")
    out = json.loads(subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    assert all(REASON_CODES[k] == v for k, v in out["codes"].items())
    assert out["ev"] == [["missed", "1"], ["lapsed", None]]  # nothing can be collected on a cancelled instruction
    assert [h["paid"] for h in out["hist"]] == [False, False] and out["status"] == "lapsed"
