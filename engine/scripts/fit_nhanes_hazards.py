"""Fit how much each health factor raises the death rate, from NHANES
1999-2018 linked to US death records through 2019 (US public domain data).

Writes insurer/data/nhanes_hazard_ratios.csv. Needs numpy and pandas (a
development tool only; the simulation itself has no dependencies):

    pip install numpy pandas
    python scripts/fit_nhanes_hazards.py --download DIR     # fetch files into DIR
    python scripts/fit_nhanes_hazards.py --data DIR         # fit and write the table
    python scripts/fit_nhanes_hazards.py --data DIR --check # compare with the committed table

Model: Poisson regression of deaths on person-years from the exam (equivalent
to a proportional hazards model with a log-linear baseline in age), adults 18
to 79 at exam, unweighted. Covariates: age, age squared, sex, current and
former smoking, BMI bands (reference 18.5 to 25), and ever told of diabetes,
high blood pressure, heart attack, cancer and asthma.

These are US hazard ratios. The simulation uses them only as relative effects
and rescales them so the synthetic English population's average death rate
matches the ONS life table ("rescaled to UK", decided 18 Dec 2026).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

CYCLES = [("1999", ""), ("2001", "_B"), ("2003", "_C"), ("2005", "_D"), ("2007", "_E"),
          ("2009", "_F"), ("2011", "_G"), ("2013", "_H"), ("2015", "_I"), ("2017", "_J")]
FILES = ["DEMO", "BMX", "SMQ", "DIQ", "BPQ", "MCQ"]
NHANES = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{y}/DataFiles/{f}{s}.xpt"
MORT = ("https://ftp.cdc.gov/pub/Health_Statistics/NCHS/datalinkage/linked_mortality/"
        "NHANES_{y}_{e}_MORT_2019_PUBLIC.dat")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "insurer" / "data" / "nhanes_hazard_ratios.csv"
MANIFEST = ROOT / "insurer" / "data" / "nhanes_manifest.json"


def sources():
    for y, s in CYCLES:
        for f in FILES:
            yield f"{f}{s}.xpt", NHANES.format(y=y, f=f, s=s)
        yield f"NHANES_{y}_{int(y) + 1}_MORT_2019_PUBLIC.dat", MORT.format(y=y, e=int(y) + 1)


def download(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for name, url in sources():
        if not (d / name).exists():
            urllib.request.urlretrieve(url, d / name)


def manifest(d: Path) -> dict[str, str]:
    return {name: hashlib.sha256((d / name).read_bytes()).hexdigest() for name, _ in sources()}


def load(d: Path):
    import pandas as pd

    frames = []
    for y, s in CYCLES:
        df = pd.read_sas(d / f"DEMO{s}.xpt")[["SEQN", "RIDAGEYR", "RIAGENDR"]]
        for f, cols in [("BMX", ["BMXBMI"]), ("SMQ", ["SMQ020", "SMQ040"]), ("DIQ", ["DIQ010"]),
                        ("BPQ", ["BPQ020"]), ("MCQ", ["MCQ160E", "MCQ220", "MCQ010"])]:
            df = df.merge(pd.read_sas(d / f"{f}{s}.xpt")[["SEQN"] + cols], on="SEQN", how="left")
        mort = pd.read_fwf(d / f"NHANES_{y}_{int(y) + 1}_MORT_2019_PUBLIC.dat",
                           colspecs=[(0, 6), (14, 15), (15, 16), (45, 48)],
                           names=["SEQN", "eligstat", "mortstat", "permth_exm"], na_values=["."])
        frames.append(df.merge(mort, on="SEQN", how="inner"))
    return pd.concat(frames, ignore_index=True)


def design(df):
    import numpy as np

    df = df[(df.eligstat == 1) & df.RIDAGEYR.between(18, 79) & df.BMXBMI.notna()
            & df.permth_exm.notna() & (df.permth_exm > 0)
            & df.SMQ020.isin([1, 2]) & df.DIQ010.isin([1, 2, 3]) & df.BPQ020.isin([1, 2])
            & df.MCQ160E.isin([1, 2]) & df.MCQ220.isin([1, 2]) & df.MCQ010.isin([1, 2])].copy()
    current = (df.SMQ020 == 1) & df.SMQ040.isin([1, 2])
    former = (df.SMQ020 == 1) & (df.SMQ040 == 3)
    age = (df.RIDAGEYR - 50) / 10
    bmi = df.BMXBMI
    cols = {
        "intercept": np.ones(len(df)), "age_per_10y": age, "age_squared": age ** 2,
        "male": (df.RIAGENDR == 1).astype(float),
        "current_smoker": current.astype(float), "former_smoker": former.astype(float),
        "bmi_under_18_5": (bmi < 18.5).astype(float), "bmi_25_30": bmi.between(25, 30, "left").astype(float),
        "bmi_30_35": bmi.between(30, 35, "left").astype(float), "bmi_35_40": bmi.between(35, 40, "left").astype(float),
        "bmi_40_plus": (bmi >= 40).astype(float),
        "diabetes": (df.DIQ010 == 1).astype(float), "hypertension": (df.BPQ020 == 1).astype(float),
        "heart_attack": (df.MCQ160E == 1).astype(float), "cancer": (df.MCQ220 == 1).astype(float),
        "asthma": (df.MCQ010 == 1).astype(float),
    }
    X = np.column_stack([np.asarray(v, dtype=float) for v in cols.values()])
    return list(cols), X, df.mortstat.to_numpy(float), (df.permth_exm / 12).to_numpy(float)


def poisson(X, y, exposure, iters=50):
    import numpy as np

    beta = np.zeros(X.shape[1])
    beta[0] = np.log(y.sum() / exposure.sum())
    off = np.log(exposure)
    for _ in range(iters):
        mu = np.exp(X @ beta + off)
        step = np.linalg.solve(X.T @ (X * mu[:, None]), X.T @ (y - mu))
        beta += step
        if np.max(np.abs(step)) < 1e-10:
            break
    mu = np.exp(X @ beta + off)
    se = np.sqrt(np.diag(np.linalg.inv(X.T @ (X * mu[:, None]))))
    return beta, se


def fit(d: Path) -> str:
    import numpy as np

    names, X, y, exposure = design(load(d))
    beta, se = poisson(X, y, exposure)
    lines = [f"# NHANES 1999-2018 linked mortality to 2019; n={len(y)}, deaths={int(y.sum())}, "
             f"person_years={exposure.sum():.0f}",
             "factor,hazard_ratio,lower_95,upper_95,people_with_factor"]
    for i, n in enumerate(names):
        if n == "intercept":
            continue
        cnt = int(X[:, i].sum()) if n not in ("age_per_10y", "age_squared") else len(y)
        lines.append(f"{n},{np.exp(beta[i]):.4f},{np.exp(beta[i] - 1.96 * se[i]):.4f},"
                     f"{np.exp(beta[i] + 1.96 * se[i]):.4f},{cnt}")
    return "\n".join(lines) + "\n"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--download")
    p.add_argument("--data")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.download:
        download(Path(a.download))
        return 0
    d = Path(a.data)
    m = manifest(d)
    if MANIFEST.exists() and json.loads(MANIFEST.read_text()) != m:
        print("downloaded files differ from the pinned manifest; CDC may have republished them", file=sys.stderr)
        if a.check:
            return 2
    table = fit(d)
    if a.check:
        same = OUT.read_text() == table
        print("MATCH" if same else "DIFFERENT")
        return 0 if same else 1
    OUT.write_text(table)
    MANIFEST.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
