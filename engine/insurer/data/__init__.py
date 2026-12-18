"""Loaders for the open data tables committed in this folder (see README.md)."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def life_table() -> dict[str, dict[int, float]]:
    """ONS national life table, England 2023-2025: qx by sex ('M', 'F') and age."""
    out: dict[str, dict[int, float]] = {"M": {}, "F": {}}
    with (HERE / "ons_life_table_england.csv").open() as f:
        for r in csv.DictReader(f):
            out["M"][int(r["age"])] = float(r["qx_male"])
            out["F"][int(r["age"])] = float(r["qx_female"])
    return out


def qx(sex: str, age: int) -> float:
    t = life_table()[sex]
    return t[min(max(age, 0), max(t))]


@lru_cache(maxsize=1)
def imd_multipliers() -> dict[int, dict[str, float]]:
    """Death-rate multiplier by IMD decile and sex, calibrated to ONS life expectancy."""
    with (HERE / "imd_mortality_multipliers.csv").open() as f:
        return {int(r["imd_decile"]): {"M": float(r["k_male"]), "F": float(r["k_female"])} for r in csv.DictReader(f)}


@lru_cache(maxsize=1)
def hazard_ratios() -> dict[str, float]:
    """Hazard ratios fitted on NHANES linked mortality (scripts/fit_nhanes_hazards.py)."""
    with (HERE / "nhanes_hazard_ratios.csv").open() as f:
        rows = csv.DictReader(line for line in f if not line.startswith("#"))
        return {r["factor"]: float(r["hazard_ratio"]) for r in rows}


@lru_cache(maxsize=1)
def gilt_curves() -> list[tuple[str, dict[int, float]]]:
    """Bank of England nominal gilt spot curves at month ends: [(date, {maturity: rate as a fraction})]."""
    with (HERE / "boe_gilt_spot_curves.csv").open() as f:
        rows = list(csv.DictReader(f))
    return [(r["month_end"], {int(k[1:]): float(v) / 100 for k, v in r.items() if k.startswith("y")}) for r in rows]


@lru_cache(maxsize=1)
def life_cover_holding() -> dict[str, dict[str, float]]:
    """Share of UK adults holding life cover by sex, age band and IMD decile (FCA Financial Lives 2024)."""
    out: dict[str, dict[str, float]] = {}
    with (HERE / "life_cover_holding.csv").open() as f:
        for r in csv.DictReader(f):
            out.setdefault(r["group"], {})[r["value"]] = float(r["share_holding_life_cover"])
    return out
