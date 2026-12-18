"""Rebuild insurer/data/boe_gilt_spot_curves.csv: Bank of England UK nominal
government liability spot curve, month ends from January 2016, at whole-year
maturities 1 to 25 (percent a year, as published).

Source: Bank of England yield curve data, "glcnominalmonthedata.zip",
https://www.bankofengland.co.uk/statistics/yield-curves . Used under the Bank
of England's terms for its statistical data (see https://www.bankofengland.co.uk/legal).

    python scripts/build_yield_curves.py --check
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import urllib.request
import zipfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from xlsx import read_sheet  # noqa: E402

SOURCE_URL = "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/glcnominalmonthedata.zip"
SOURCE_SHA256 = "0888b43080f19404ee9cd5df2d71b1351957f2830e81a2b819a4895a0c13fc76"  # downloaded 2026-12-18
FILES = ["GLC Nominal month end data_2016 to 2024.xlsx", "GLC Nominal month end data_2025 to present.xlsx"]
MATURITIES = list(range(1, 26))
OUT = Path(__file__).resolve().parent.parent / "insurer" / "data" / "boe_gilt_spot_curves.csv"


def build(zip_path: str) -> str:
    z = zipfile.ZipFile(zip_path)
    tmp = Path(tempfile.mkdtemp())
    lines = ["month_end," + ",".join(f"y{m}" for m in MATURITIES)]
    for name in FILES:
        z.extract(name, tmp)
        rows = read_sheet(str(tmp / name), "4. spot curve")
        header = next(r for r in rows if r and r[0] == "years:")
        idx = {m: header.index(m) for m in MATURITIES}
        for r in rows:
            if not r or not isinstance(r[0], (int, float)):
                continue
            d = date(1899, 12, 30) + timedelta(days=int(r[0]))
            vals = [r[idx[m]] if idx[m] < len(r) else None for m in MATURITIES]
            # fill missing long maturities flat from the longest published point
            last = None
            out = []
            for v in vals:
                last = v if isinstance(v, (int, float)) else last
                out.append(last)
            if out[0] is None:
                continue
            lines.append(d.isoformat() + "," + ",".join(f"{v:.4f}" for v in out))
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--source")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    path = a.source
    if not path:
        path = tempfile.mktemp(suffix=".zip")
        req = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0"})
        Path(path).write_bytes(urllib.request.urlopen(req).read())
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if digest != SOURCE_SHA256:
        print(f"source hash {digest} does not match the pinned {SOURCE_SHA256}; the Bank updates this file "
              "monthly, so rebuild with the new hash if you want later months", file=sys.stderr)
        return 2
    table = build(path)
    if a.check:
        same = OUT.read_text() == table
        print("MATCH" if same else "DIFFERENT")
        return 0 if same else 1
    OUT.write_text(table)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
