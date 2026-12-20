"""Recompute the Company data page's headline figures from the published CSV alone (build plan section 16).

    python scripts/recompute_analytics.py                       # the latest published night
    python scripts/recompute_analytics.py --csv analytics.csv --json analytics.json

It deliberately doesn't import the engine: it reads the CSV with Python's standard library, adds the columns up
itself, and compares its answers with the totals the company published. Any difference is printed and the script
exits 1.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import urllib.request

OPS = "https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/"


def read(src: str) -> str:
    if src.startswith("https://"):
        req = urllib.request.Request(src, headers={"User-Agent": "larkfield-recompute"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode()
    with open(src, encoding="utf-8") as f:
        return f.read()


def recompute(rows: list[dict[str, str]]) -> dict[str, float | int | None]:
    num = lambda r, k: float(r[k]) if r.get(k) not in ("", None) else 0.0  # noqa: E731
    col = lambda k: round(sum(num(r, k) for r in rows), 2)  # noqa: E731
    presented, unpaid = col("dd_presented"), col("dd_unpaid")
    return {
        "months": len(rows),
        "applications": int(col("applications")),
        "policies_issued": int(col("policies_issued")),
        "premiums_collected_gbp": col("premiums_collected_gbp"),
        "claims_paid_gbp": col("claims_paid_gbp"),
        "first_time_collection_rate": round(1 - unpaid / presented, 4) if presented else None,
        "complaints_opened": int(col("complaints_opened")),
        "decisions": int(col("decisions")),
        "sign_offs": int(col("sign_offs")),
        "in_force_at_end": int(num(rows[-1], "in_force")) if rows else 0,
        "lowest_solvency_ratio": min((num(r, "solvency_ratio") for r in rows), default=None),
    }


def compare(mine: dict, published: dict) -> list[str]:
    diffs = []
    for k, v in mine.items():
        p = published.get(k)
        if (v is None) != (p is None) or (v is not None and abs(float(v) - float(p)) > 0.005):
            diffs.append(f"{k}: recomputed {v}, published {p}")
    return diffs


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--csv", default=OPS + "analytics.csv")
    a.add_argument("--json", default=OPS + "analytics.json")
    args = a.parse_args(argv)
    rows = list(csv.DictReader(io.StringIO(read(args.csv))))
    published = json.loads(read(args.json))["totals"]
    mine = recompute(rows)
    diffs = compare(mine, published)
    for k, v in mine.items():
        print(f"{k:28} {v}")
    if diffs:
        print("\nDifferences:\n" + "\n".join(diffs))
        return 1
    print(f"\nAll {len(mine)} figures agree with the published totals.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
