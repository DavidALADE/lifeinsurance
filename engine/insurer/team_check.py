"""One command for anyone to check the Collections and Credit control team (build plan section 15):

    cd engine && python -m insurer team-check

1. The scripted arrears cases (tests/test_credit_control.py, one per path through credit control), if pytest is
   installed.
2. A year of the company with errors planted in its own books in three months, plus the problems the simulated bank
   plants every month: every book error must stop the close, every bank problem must be handled as intended.
3. The same year run again: every team measure and the work queue must come out the same.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

PLANT_MONTHS = ("2027-03", "2027-07", "2027-11")


def year(seed: int = 3, applicants: int = 40):
    from .ledger import Ledger
    from .sim.light import run_light
    return run_light(months=12, applicants_per_month=applicants, seed=seed, ledger=Ledger(None),
                     plant_book_errors=set(PLANT_MONTHS))[0]


def team_rows(company) -> list[dict[str, Any]]:
    from . import analytics as A
    ids = ["month"] + [m["id"] for m in A.MEASURES if m["group"] in ("collections", "credit", "team")]
    return [{k: r[k] for k in ids} for r in A.monthly_dataset(company)]


def run(seed: int = 3, applicants: int = 40) -> dict[str, Any]:
    from .gates import gate_a
    from .money import score_planted
    out: dict[str, Any] = {}
    here = Path(__file__).resolve().parent.parent
    if importlib.util.find_spec("pytest") is not None:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_credit_control.py"], cwd=here,
                           capture_output=True, text=True)
        out["scripted_cases"] = {"passed": r.returncode == 0, "detail": re.sub(r" in [0-9.]+s", "", (r.stdout.strip().splitlines() or [""])[-1])}
    else:
        out["scripted_cases"] = {"passed": None, "detail": "pytest is not installed: pip install pytest"}
    c = year(seed, applicants)
    by = {m["month"]: m for m in c.money.months}
    stopped = [m for m in PLANT_MONTHS if by[f"M{m}"]["close"]["status"] == "closed_with_sign_off"
               and "bank_reconciled" in by[f"M{m}"]["close"]["failed"]]
    clean = all(m["close"]["status"] == "closed" for k, m in by.items() if k[1:] not in PLANT_MONTHS)
    sc = score_planted(c)
    out["book_errors"] = {"passed": len(stopped) == len(PLANT_MONTHS) and clean,
                          "detail": f"{len(stopped)} of {len(PLANT_MONTHS)} planted book errors stopped the close; "
                                    f"other months closed on their own: {'yes' if clean else 'NO'}"}
    out["bank_problems"] = {"passed": sc["wrong"] == 0,
                            "detail": f"{sc['handled_right'] + sc['parked_safely']} of {sc['planted']} problems planted by the "
                                      f"bank handled as intended ({sc['parked_safely']} held safely in suspense)"}
    out["gate_a"] = {"passed": gate_a(list(c.ledger))["passed"], "detail": "every sign-off before the step it guards"}
    q = c.queue
    out["work_queue"] = {"passed": all(t["closed"] is None or t["closed"] >= t["opened"] for t in q.tickets.values()),
                         "detail": f"{len(q.tickets)} tickets, {len(q.open_tickets())} open at the end"}
    again = year(seed, applicants)
    same = team_rows(c) == team_rows(again) and list(c.queue.tickets.values()) == list(again.queue.tickets.values())
    out["reruns_the_same"] = {"passed": same, "detail": "every team measure and every ticket identical on a second run"}
    out["ok"] = all(v["passed"] is not False for k, v in out.items() if isinstance(v, dict))
    return out


def main() -> int:
    res = run()
    for k, v in res.items():
        if isinstance(v, dict):
            mark = {True: "PASS", False: "FAIL", None: "SKIP"}[v["passed"]]
            print(f"{mark}  {k.replace('_', ' ')}: {v['detail']}")
    print("All checks passed." if res["ok"] else "Some checks failed.")
    return 0 if res["ok"] else 1
