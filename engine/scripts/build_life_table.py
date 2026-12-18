"""Rebuild insurer/data/ons_life_table_england.csv from the ONS National life
tables for England (period 2023 to 2025), Open Government Licence v3.0.

    python scripts/build_life_table.py            # download, check hash, rebuild
    python scripts/build_life_table.py --check    # compare with the committed copy

Keeps qx (the chance of dying before the next birthday) by single year of age
for males and females.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from xlsx import read_sheet  # noqa: E402

SOURCE_URL = ("https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/birthsdeathsandmarriages/"
              "lifeexpectancies/datasets/nationallifetablesenglandreferencetables/current/nlte198020233.xlsx")
SOURCE_SHA256 = "fc3e7f0be5ce71bb038cd3f2df20dd30dddf42cbe942069127af3bc8cffc6efd"  # downloaded 2026-12-18
SHEET = "2023-2025"
OUT = Path(__file__).resolve().parent.parent / "insurer" / "data" / "ons_life_table_england.csv"


def build(path: str) -> str:
    rows = read_sheet(path, SHEET)
    header = next(i for i, r in enumerate(rows) if r and r[0] == "age")
    cols = rows[header]
    m_q = cols.index("qx")
    f_age = cols.index("age", 1)
    f_q = cols.index("qx", f_age)
    lines = ["age,qx_male,qx_female"]
    for r in rows[header + 1:]:
        if not r or not isinstance(r[0], int):
            continue
        assert r[f_age] == r[0]
        lines.append(f"{r[0]},{r[m_q]},{r[f_q]}")
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.source:
        path = args.source
    else:
        path = tempfile.mktemp(suffix=".xlsx")
        urllib.request.urlretrieve(SOURCE_URL, path)
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        print(f"source hash {digest} does not match the pinned {SOURCE_SHA256}; ONS may have republished it",
              file=sys.stderr)
        return 2
    table = build(path)
    if args.check:
        same = OUT.read_text() == table
        print("MATCH" if same else "DIFFERENT")
        return 0 if same else 1
    OUT.write_text(table)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
