"""The public website: the sandbox runs in the visitor's browser and never
waits for a particular person."""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

from insurer.ledger import verify_entries
from insurer.sandbox import browser
from insurer.sandbox.server import Sandbox, dispatch

ROOT = Path(__file__).resolve().parent.parent
BIG = {
    "applicant": {"first_name": "Alex", "last_name": "Example", "date_of_birth": "1990-05-17", "occupation_class": 1},
    "cover": {"sum_assured": 2_000_000, "term_years": 25},
    "health": {"height_cm": 175, "weight_kg": 75, "smoker": False, "units_alcohol_per_week": 8, "conditions": []},
}


def test_simulated_reviewer_clears_a_gate_and_is_labelled():
    s = Sandbox(today="2027-01-01")
    status, case = dispatch(s, "POST", "/api/applications", BIG, {})
    assert status == 201 and case["status"] == "pending_human"
    status, case = dispatch(s, "POST", f"/api/reviews/{case['case_id']}/simulated", {}, {})
    assert status == 200 and case["status"] == "quoted"
    review = [e for e in s.company.ledger if e["event"] == "human.review"][0]
    assert review["actor_type"] == "simulated_human" and review["actor"].startswith("Simulated ")
    assert dispatch(s, "POST", f"/api/reviews/{case['case_id']}/simulated", {}, {})[0] == 400


def test_whole_company_runs_without_anyone_and_ledger_downloads():
    s = Sandbox(today="2027-01-01")
    status, r = dispatch(s, "POST", "/api/company/run", {"years": 1, "applicants_per_month": 5, "seed": 3}, {})
    assert status == 200 and r["summary"]["months"] == 12 and r["ledger"]["verified"]
    assert "--seed 3" in r["command"]
    lines = dispatch(s, "GET", "/api/company/ledger.jsonl", {}, {})[1]["jsonl"].splitlines()
    assert len(lines) == r["ledger"]["entries"]
    assert verify_entries([json.loads(x) for x in lines]).ok
    assert dispatch(s, "POST", "/api/company/run", {"years": 99}, {})[0] == 400


def test_browser_entry_point():
    browser.reset(today="2027-01-01")
    out = json.loads(browser.call("POST", "/api/applications/random", json.dumps({"seed": 1})))
    assert out["status"] == 201
    assert json.loads(browser.call("GET", "/api/ledger/verify"))["payload"]["ok"]
    assert json.loads(browser.call("POST", "/api/applications", "[1]"))["status"] == 400
    assert json.loads(browser.call("GET", "/api/nope"))["status"] == 404


def test_site_builds(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_site.py"), "--out", str(tmp_path / "s")], check=True)
    page = (tmp_path / "s" / "index.html").read_text()
    assert 'src="boot.js"' in page and "simulated reviewer" in page
    names = zipfile.ZipFile(tmp_path / "s" / "insurer.zip").namelist()
    assert "insurer/sandbox/browser.py" in names and "insurer/data/census_seed.csv" in names
