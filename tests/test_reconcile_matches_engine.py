"""Section 15: the browser's reconciliation (site/js/reconcile.js) gives the Finance agent's answer, on real simulated
months and on months with problems planted by the website's own planting code."""

import json
import subprocess
from pathlib import Path

from insurer.agents.finance import FinanceAgent
from insurer.ledger import Ledger
from insurer.sim.light import run_light
from insurer.sim.nightly import as_read

ROOT = Path(__file__).resolve().parent.parent
KINDS = ["book_twice", "bank_missing", "wrong_amount", "unknown_line"]


def months():
    c, _ = run_light(months=6, applicants_per_month=30, seed=5, ledger=Ledger(None), plant_book_errors={"2027-04"})
    mt = c.money
    out = []
    for m in mt.months:
        (a, b), (d, e) = m["marks"]["bank"], m["marks"]["book"]
        out.append({"statement": [{k: x.get(k) for k in ("line", "date", "type", "reference", "amount")} for x in mt.bank.statement[a:b]],
                    "cash_book": [as_read(x, m["month"]) for x in mt.cash_book[d:e]],
                    "engine": m})
    return out


def node(cases):
    r = subprocess.run(["node", str(ROOT / "tests" / "reconcile_cli.js")], input=json.dumps(cases), capture_output=True,
                       text=True, check=True)
    return json.loads(r.stdout)


def engine(statement, cash_book):
    return FinanceAgent()._reconcile({"month": "M", "statement": statement, "cash_book": cash_book}).output


def same(js, py):
    key = lambda u: (u["side"], u["type"], u["reference"], round(u["amount"], 2))  # noqa: E731
    return (js["lines"] == py["lines"] and js["matched"] == py["matched"]
            and [t["action"] for t in js["to_explain"]] == [t["action"] for t in py["to_explain"]]
            and [key(u) for u in js["unexplained"]] == [key(u) for u in py["unexplained"]])


def test_published_months_reconcile_the_same_in_the_browser():
    ms = months()
    res = node([{"statement": m["statement"], "cash_book": m["cash_book"]} for m in ms])
    for m, r in zip(ms, res):
        py = engine(m["statement"], m["cash_book"])
        assert same(r["result"], py)
        # the final reconciliation the close used found the same differences
        assert len(py["unexplained"]) == len(m["engine"]["reconciliation"]["unexplained"])
    assert any(len(m["engine"]["reconciliation"]["unexplained"]) for m in ms)  # the planted book error shows


def test_every_planted_problem_is_caught_by_both():
    ms = [m for m in months() if not m["engine"]["reconciliation"]["unexplained"]]
    cases = [{"statement": m["statement"], "cash_book": m["cash_book"], "plant": [k], "seed": 7} for m in ms[:2] for k in KINDS]
    cases.append({"statement": ms[0]["statement"], "cash_book": ms[0]["cash_book"], "plant": KINDS, "seed": 3})
    for r in node(cases):
        py = engine(r["inputs"]["statement"], r["inputs"]["cash_book"])
        assert same(r["result"], py)
        assert py["unexplained"], "a planted problem must leave a difference"
