"""The website's closure rules use the engine's numbers: the cancellation window is 30 days from the start
(Onboarding agent), and since section 14 the credit control rules and letters are the Credit Control Agent's."""

import json
import pathlib
import subprocess
from datetime import date, timedelta

from insurer.agents import credit_control as CC

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_cancellation_window_and_credit_control_rules_match_engine():
    script = ("const C=require('./site/js/closure.js');const O=require('./site/js/onboarding.js');"
              "console.log(JSON.stringify({rules:C.RULES,letters:C.LETTERS,window:O.policyDates('2027-03-01',25).cancellation_window_ends}))")
    out = json.loads(subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    assert out["window"] == (date(2027, 3, 1) + timedelta(days=30)).isoformat()
    r = out["rules"]
    assert (r["GRACE_DAYS"], tuple(r["CONTACT_DAYS"]), r["REPRESENT_AFTER_DAYS"], r["MAX_HOLIDAY_MONTHS"],
            r["HOLIDAY_REPAY_MONTHS"], r["HOLIDAY_GAP_MONTHS"], r["REINSTATE_MONTHS"], r["REINSTATE_NO_QUESTIONS_MONTHS"]) == (
        CC.GRACE_DAYS, CC.CONTACT_DAYS, CC.REPRESENT_AFTER_DAYS, CC.MAX_HOLIDAY_MONTHS, CC.HOLIDAY_REPAY_MONTHS,
        CC.HOLIDAY_GAP_MONTHS, CC.REINSTATE_MONTHS, CC.REINSTATE_NO_QUESTIONS_MONTHS)
    assert out["letters"] == CC.LETTERS  # the same fixed wording, word for word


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
    # Nothing can be collected on a cancelled instruction; with no reply the 30-day grace period ends in a lapse.
    assert out["ev"] == [["missed", "1"], ["lapsed", None]]
    assert [h["paid"] for h in out["hist"]] == [False] and out["status"] == "lapsed"
