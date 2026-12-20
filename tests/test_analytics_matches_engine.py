"""Section 16: the gateway's commentary number rule (gateway/src/analytics.js) gives the same answer as the engine's
(engine/insurer/analytics.py) on the same texts and rows, and the published five-year view starts with the nightly
company's own months."""

import json
import pathlib
import subprocess

from insurer import analytics as A

ROOT = pathlib.Path(__file__).resolve().parent.parent

ROWS = [
    {"month": "M2027-02", "applications": 50, "in_force": 61, "premiums_collected_gbp": 9120.4, "first_time_collection_rate": 0.9836,
     "solvency_ratio": 6.092, "complaints_opened": 3, "claims_paid_gbp": 0},
    {"month": "M2027-03", "applications": 50, "in_force": 95, "premiums_collected_gbp": 14830.77, "first_time_collection_rate": 0.9895,
     "solvency_ratio": 6.264, "complaints_opened": 4, "claims_paid_gbp": 50000},
]
TEXTS = [
    "In M2027-03 in force rose from 61 to 95; premiums £14,831 (98.95% first time). Solvency 6.26 against 1.5.",
    "Claims paid were £50,000 and complaints rose from 3 to 4, or 4.2 per 1,000 policies.",
    "Solvency fell to 5.9.",
    "Premiums were £9,120.40 last month and £14,830.77 this month; 99% collected.",
]


def test_commentary_rule_matches_engine():
    rows = [{k: r.get(k) for k in ["month", *A.IDS]} for r in ROWS]
    script = ("import('./gateway/src/analytics.js').then(m=>{const i=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(i.texts.map(t=>m.checkCommentary(t,i.rows,i.dictionary))))})")
    out = json.loads(subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True,
                                    input=json.dumps({"texts": TEXTS, "rows": rows, "dictionary": A.MEASURES})).stdout)
    assert out == [A.check_commentary(t, rows) for t in TEXTS]
    assert [o["passed"] for o in out] == [True, False, False, True]


def test_projection_starts_with_the_nightly_companys_months():
    """The nightly run replays from launch with seed 1 and 50 applicants a month: its first months must be the five-year
    view's first months, or the page would be comparing two different companies."""
    from insurer.ledger import Ledger
    from insurer.sim.light import run_full
    p = json.loads((ROOT / "site" / "data" / "analytics-projection.json").read_text())
    s = p["settings"]
    company, _ = run_full(years=1, applicants_per_month=s["applicants_per_month"], seed=s["base_seed"], ledger=Ledger(None),
                          months_override=2)
    rows = A.monthly_dataset(company)
    for i, r in enumerate(rows):
        for k in A.IDS:
            assert p["base"][k][i] == r[k], (k, i)
    assert set(p["base"]) == set(A.IDS)
