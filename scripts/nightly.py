"""The nightly back-office run (build plan section 8), as run by .github/workflows/nightly.yml.

    python scripts/nightly.py --ops ops --export export.json --today 2027-01-05 --ledger ledger.jsonl

1. Merge the gateway's anonymised export into the kept book (ops/book.json). The gateway deletes policies after
   90 days; the kept book doesn't, so the company keeps every visitor policy it ever wrote. An export that is
   missing or unreadable (gateway down) is recorded, and the night runs on the kept book.
2. Run the engine's nightly command on the combined book.
3. Publish: ops/latest.json (the night's full report), ops/history/<date>.json (the same without the monthly
   table), ops/nights.json (one line per night, used to count unattended nights in a row) and ops/agents.json (what
   each agent did: counts, top reasons, its latest decisions and their sign-offs, for the How it's run page).
   latest.json includes the Collections desk (section 13): the month's Direct Debits, unpaid items by reason,
   arrears, the bank reconciliation, suspense and the month-end close pack.
   Section 16 adds ops/analytics.json (the monthly dataset with its data dictionary, totals, reconciliation and a
   rules-written commentary) and ops/analytics.csv (the same rows, one per simulated month).
   Section 22 adds ops/executive.json (the executive dashboard: eight numbers with their status, source, owner and
   refresh, and how the company's data is kept).

Everything written to ops/ is public. It holds no names, dates of birth, contact or bank details: the export
never contained them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from insurer.ledger import Ledger, verify_file  # noqa: E402
from insurer.analytics import MEASURES, to_csv  # noqa: E402
from insurer.sim.activity import agent_activity  # noqa: E402
from insurer.sim.nightly import run_nightly  # noqa: E402

FIELDS = {"id", "issued_at", "start_date", "end_date", "age_next_birthday", "smoker", "occupation_class", "sum_assured",
          "term_years", "monthly_premium", "rating_multiplier", "underwriting_outcome", "basis", "status", "closure",
          "claim"}
LAUNCH = "2026-12-18"


def load(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def merge(kept: list[dict], export: dict | None) -> tuple[list[dict], dict]:
    """Newer facts win (a policy that has since ended); policies the gateway has deleted stay."""
    by_id = {p["id"]: p for p in kept}
    added = updated = 0
    for p in (export or {}).get("policies", []):
        p = {k: v for k, v in p.items() if k in FIELDS}  # keep only known fields, whatever the export sends
        if not str(p.get("id", "")).startswith("V-"):
            continue
        if p["id"] not in by_id:
            added += 1
        elif by_id[p["id"]] != p:
            updated += 1
        by_id[p["id"]] = p
    book = sorted(by_id.values(), key=lambda p: (p.get("issued_at") or "", p["id"]))
    return book, {"export_ok": export is not None, "added": added, "updated": updated, "kept": len(book)}


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--ops", required=True)
    a.add_argument("--export", required=True)
    a.add_argument("--today", required=True)
    a.add_argument("--ledger", required=True)
    a.add_argument("--launch", default=LAUNCH)
    a.add_argument("--applicants-per-month", type=int, default=50)
    args = a.parse_args(argv)

    ops = Path(args.ops)
    (ops / "history").mkdir(parents=True, exist_ok=True)
    export = load(Path(args.export), None)
    if export is not None and not isinstance(export.get("policies"), list):
        export = None
    book, intake = merge(load(ops / "book.json", {"policies": []})["policies"], export)
    (ops / "book.json").write_text(json.dumps({"note": "Visitors' fictional policies, anonymised.", "policies": book}, indent=1))

    Path(args.ledger).unlink(missing_ok=True)
    report = run_nightly(book, args.launch, args.today, applicants_per_month=args.applicants_per_month,
                         ledger=Ledger(args.ledger))
    check = verify_file(args.ledger)
    with open(args.ledger, "rb") as f:
        f.seek(max(0, f.seek(0, 2) - 4096))
        head = json.loads(f.read().decode().strip().splitlines()[-1])["hash"]
    g = report["summary"]["gates"]
    report["intake"] = intake
    report["ledger"] = {"verified": check.ok, "entries": check.entries, "head_hash": head,
                        "note": "Ledger hashes include clock times, so a rerun gives the same figures but new hashes."}
    report["replay"] = (f"cd engine && python -m insurer nightly --book ../ops/book.json --launch {args.launch} "
                        f"--today {args.today} --applicants-per-month {args.applicants_per_month}")
    ok = (check.ok and g["A"]["passed"] and g["B"]["status"] != "failed"
          and all(c["passed"] for c in report["analytics"]["reconciliation"]))
    report["ok"] = ok
    an = report.pop("analytics")
    ex = report.pop("executive")
    report["analytics"] = {k: v for k, v in an.items() if k != "rows"}  # the rows are in analytics.json and .csv
    (ops / "latest.json").write_text(json.dumps(report, indent=1))
    (ops / "history" / f"{args.today}.json").write_text(json.dumps({k: v for k, v in report.items() if k != "monthly"}, indent=1))

    (ops / "analytics.json").write_text(json.dumps({"night": report["night"], "date": args.today, "dictionary": MEASURES, **an},
                                                   separators=(",", ":")))
    (ops / "analytics.csv").write_text(to_csv(an["rows"]))
    (ops / "executive.json").write_text(json.dumps({"night": report["night"], "date": args.today, **ex}, indent=1))

    activity = agent_activity(Ledger(args.ledger))
    (ops / "agents.json").write_text(json.dumps({"night": report["night"], "date": args.today, **activity}, separators=(",", ":")))

    nights = [n for n in load(ops / "nights.json", []) if n.get("date") != args.today]
    nights.append({"date": args.today, "night": report["night"], "simulated_month": report["simulated_month"], "ok": ok,
                   "export_ok": intake["export_ok"], "visitor_policies": report["book"]["visitor_policies"],
                   "solvency_ratio": report["solvency_ratio"], "gate_a": g["A"]["passed"], "gate_b": g["B"]["status"],
                   "analytics_agrees_with_books": all(c["passed"] for c in an["reconciliation"]),
                   "books": ((report.get("collections") or {}).get("month") or {}).get("close", {}).get("status")})
    nights.sort(key=lambda n: n["date"])
    (ops / "nights.json").write_text(json.dumps(nights, indent=1))
    print(json.dumps(nights[-1], indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
