"""Rebuild insurer/data/census_seed.csv from the ONS Census 2021 public
microdata teaching sample (England and Wales, 1%, Open Government Licence v3.0).

Anyone can run this to check the committed table came from the published file:

    python scripts/build_census_seed.py            # downloads, checks the hash, rebuilds
    python scripts/build_census_seed.py --check    # rebuild and compare with the committed copy

Only England, ages 16 to 64 (the bands that cover our entry ages 18 to 65), and
only the columns the synthetic population uses are kept. The output is a count
table, not individual records.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import sys
import urllib.request
from collections import Counter
from pathlib import Path

SOURCE_URL = ("https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/populationandmigration/"
              "populationestimates/datasets/publicmicrodatateachingsampleenglandandwalescensus2021/"
              "current/upload-publicmicrodatateachingsample.csv")
SOURCE_SHA256 = "22b463cde13145601a3b5cccb449c017f98778c5004e2df27d6b45a0a8274f6d"  # downloaded 2026-12-18
OUT = Path(__file__).resolve().parent.parent / "insurer" / "data" / "census_seed.csv"
KEEP_AGE_BANDS = {"2", "3", "4", "5", "6"}  # 16-24, 25-34, 35-44, 45-54, 55-64
COLUMNS = ["region", "sex", "resident_age_7d", "health_in_general", "occupation_10a"]


def build(raw: bytes) -> str:
    counts: Counter[tuple[str, ...]] = Counter()
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        if not row["region"].startswith("E12") or row["resident_age_7d"] not in KEEP_AGE_BANDS:
            continue
        if row["health_in_general"] == "-8":
            continue
        counts[tuple(row[c] for c in COLUMNS)] += 1
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(COLUMNS + ["count"])
    for key in sorted(counts):
        w.writerow(list(key) + [counts[key]])
    return out.getvalue()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source", help="use a local copy of the ONS file instead of downloading")
    p.add_argument("--check", action="store_true", help="compare with the committed table, write nothing")
    args = p.parse_args()
    raw = Path(args.source).read_bytes() if args.source else urllib.request.urlopen(SOURCE_URL).read()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SOURCE_SHA256:
        print(f"source file hash {digest} does not match the pinned {SOURCE_SHA256}; ONS may have "
              "republished it", file=sys.stderr)
        return 2
    table = build(raw)
    if args.check:
        same = OUT.read_text() == table
        print("MATCH" if same else "DIFFERENT")
        return 0 if same else 1
    OUT.write_text(table)
    print(f"wrote {OUT} ({table.count(chr(10)) - 1} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
