"""Rebuild insurer/data/imd_mortality_multipliers.csv: how much higher or lower
death rates are in each deprivation decile of England, by sex.

Sources (both ONS, Open Government Licence v3.0):
* Health state life expectancies by Index of Multiple Deprivation, England,
  2017 to 2019: life expectancy at birth by IMD decile (Tables 1 and 3).
* National life tables, England, 2017 to 2019: qx by age and sex.

Method: for each sex and decile, find the single multiplier k such that the
national 2017-2019 qx times k gives that decile's life expectancy at birth.
This assumes deprivation scales death rates by the same factor at every age,
a simplification we state openly.

    python scripts/build_deprivation.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_life_table import SOURCE_SHA256 as LT_SHA, SOURCE_URL as LT_URL  # noqa: E402
from xlsx import read_sheet  # noqa: E402

HSLE_URL = ("https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/healthandsocialcare/"
            "healthinequalities/datasets/healthstatelifeexpectanciesbyindexofmultipledeprivationengland/"
            "current/hslebyimdbirth6519032021105303.xlsx")
HSLE_SHA256 = "5c5f3ff9562ffed90b80ac829f6fcc9001a11a523cdab871d96afc0f6d999d94"  # downloaded 2026-12-18
OUT = Path(__file__).resolve().parent.parent / "insurer" / "data" / "imd_mortality_multipliers.csv"


def fetch(url, sha, local):
    path = local or tempfile.mktemp(suffix=".xlsx")
    if not local:
        urllib.request.urlretrieve(url, path)
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest != sha:
        raise SystemExit(f"{url}: hash {digest} does not match the pinned {sha}")
    return path


def national_qx(path, sheet="2017-2019"):
    rows = read_sheet(path, sheet)
    h = next(i for i, r in enumerate(rows) if r and r[0] == "age")
    cols = rows[h]
    fa = cols.index("age", 1)
    m, f = {}, {}
    for r in rows[h + 1:]:
        if r and isinstance(r[0], int):
            m[r[0]] = r[cols.index("qx")]
            f[r[fa]] = r[cols.index("qx", fa)]
    return m, f


def e0(qx: dict[int, float], k: float) -> float:
    alive, total = 1.0, 0.0
    for age in sorted(qx):
        q = min(1.0, qx[age] * k)
        total += alive * (1 - q / 2)  # deaths spread evenly through the year
        alive *= 1 - q
    return total


def solve(qx, target):
    lo, hi = 0.2, 5.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if e0(qx, mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def decile_le(path, table):
    out = {}
    for r in read_sheet(path, table):
        if len(r) > 3 and r[1] == "2017-2019" and isinstance(r[2], int) and r[2] not in out:
            out[r[2]] = r[3]
    return out


def build(lt_path, hsle_path) -> str:
    qm, qf = national_qx(lt_path)
    le_m, le_f = decile_le(hsle_path, "Table 1"), decile_le(hsle_path, "Table 3")
    lines = ["imd_decile,le_male,le_female,k_male,k_female"]
    for d in range(1, 11):
        lines.append(f"{d},{le_m[d]},{le_f[d]},{solve(qm, le_m[d]):.4f},{solve(qf, le_f[d]):.4f}")
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--life-table")
    p.add_argument("--hsle")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    table = build(fetch(LT_URL, LT_SHA, a.life_table), fetch(HSLE_URL, HSLE_SHA256, a.hsle))
    if a.check:
        same = OUT.read_text() == table
        print("MATCH" if same else "DIFFERENT")
        return 0 if same else 1
    OUT.write_text(table)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
