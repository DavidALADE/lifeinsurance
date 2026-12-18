"""Rebuild insurer/data/life_cover_holding.csv: who in the UK holds life cover,
by age band, sex and deprivation.

Source: FCA Financial Lives 2024 survey, data tables volume 3 (product
ownership), sheet "ProductHolding", row "Life insurance", column percentages
(base: all UK adults, May 2024, 17,950 respondents). Open Government Licence
v3.0. https://www.fca.org.uk/financial-lives/financial-lives-2024-survey

The FCA publishes only the most and least deprived IMD deciles (1 and 10).
Deciles 2 to 9 are a straight line between them: an assumption we state
openly, not a published figure.

This is holding (everyone who has cover today), used as a stand-in for who
buys it. A real insurer would use its own sales; the survey is the open data
closest to that.

    python scripts/build_buyer_mix.py --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_deprivation import fetch  # noqa: E402
from xlsx import read_sheet  # noqa: E402

URL = ("https://www.fca.org.uk/publication/financial-lives/"
       "financial-lives-survey-2024-tables-volume-3-product-ownership.xlsx")
SHA256 = "1dd58f144422cfa4bb89d676951a83eb675f23691902d5f08eabb52dfd90289e"  # downloaded 2026-12-18
OUT = Path(__file__).resolve().parent.parent / "insurer" / "data" / "life_cover_holding.csv"
GROUPS = ["Male", "Female", "18-24", "25-34", "35-44", "45-54", "55-64",
          "1 (10% most deprived)", "10 (10% least deprived)"]


def build(path: str) -> str:
    rows = read_sheet(path, "ProductHolding")
    header = next(r for r in rows if r and "Male" in r and "18-24" in r)
    start = next(i for i, r in enumerate(rows) if r and r[0] == "Life insurance")
    col_pct = next(r for r in rows[start:start + 6] if r and len(r) > 1 and r[1] == "Col %")
    share = {g: col_pct[header.index(g)] for g in GROUPS}
    lines = ["group,value,share_holding_life_cover,published"]
    lines += [f"sex,{g[0]},{share[g]},yes" for g in ("Male", "Female")]
    lines += [f"age_band,{g},{share[g]},yes" for g in GROUPS[2:7]]
    lo, hi = share[GROUPS[7]], share[GROUPS[8]]
    for d in range(1, 11):
        lines.append(f"imd_decile,{d},{round(lo + (hi - lo) * (d - 1) / 9, 4)},{'yes' if d in (1, 10) else 'interpolated'}")
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--xlsx", help="local copy of the FCA workbook")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    table = build(fetch(URL, SHA256, a.xlsx))
    if a.check:
        same = OUT.read_text() == table
        print("MATCH" if same else "DIFFERENT")
        return 0 if same else 1
    OUT.write_text(table)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
