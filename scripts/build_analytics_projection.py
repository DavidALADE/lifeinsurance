"""The five-year view on the Company data page (build plan section 16).

    python scripts/build_analytics_projection.py     # about 3 minutes; writes site/data/analytics-projection.json

The nightly company has only lived as many simulated months as there have been nights since launch. This runs the
same company (same seed, same 50 applicants a month, same historical gilt rates) for the full five years, plus the
same run under two other seeds, so the page can show where the nightly company is heading and how much of that is
luck. The nightly run replays from launch with seed 1, so its months are the first months of the base run here
(tests/test_analytics_projection.py checks this).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from insurer.analytics import IDS, MEASURES, monthly_dataset, totals  # noqa: E402
from insurer.ledger import Ledger  # noqa: E402
from insurer.sim.light import run_full  # noqa: E402

YEARS, APPLICANTS, BASE_SEED, OTHER_SEEDS = 5, 50, 1, (7, 42)
OUT = ROOT / "site" / "data" / "analytics-projection.json"


def run(seed: int, months: int | None = None) -> list[dict]:
    company, _ = run_full(years=YEARS, applicants_per_month=APPLICANTS, seed=seed, ledger=Ledger(None),
                          months_override=months)
    return monthly_dataset(company)


def build() -> dict:
    t = time.time()
    runs = {s: run(s) for s in (BASE_SEED, *OTHER_SEEDS)}
    base = runs[BASE_SEED]
    band = {}
    for k in IDS:
        lo, hi = [], []
        for i in range(len(base)):
            vals = [r[i][k] for r in runs.values() if r[i].get(k) is not None]
            lo.append(min(vals) if vals else None)
            hi.append(max(vals) if vals else None)
        band[k] = {"low": lo, "high": hi}
    return {
        "note": "Simulated. The same company as the nightly run, carried on for five years, under three seeds.",
        "settings": {"years": YEARS, "applicants_per_month": APPLICANTS, "base_seed": BASE_SEED, "other_seeds": list(OTHER_SEEDS),
                     "rates": "historical gilt curves from 2016-01", "start": "2027-01-01"},
        "regenerate": "python scripts/build_analytics_projection.py",
        "months": [r["month"] for r in base],
        "base": {k: [r[k] for r in base] for k in IDS},
        "band": band,
        "totals": {str(s): totals(r) for s, r in runs.items()},
        "dictionary": MEASURES,
        "seconds": round(time.time() - t),
    }


if __name__ == "__main__":
    data = build()
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(json.dumps({"out": str(OUT), "bytes": OUT.stat().st_size, "seconds": data["seconds"], "totals": data["totals"]}, indent=1))
