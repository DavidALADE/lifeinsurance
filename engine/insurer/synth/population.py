"""Census-shaped synthetic applicants for England.

Each person starts as a draw from a count table built from the ONS Census 2021
public microdata teaching sample (England, ages 16 to 64; see
scripts/build_census_seed.py and insurer/data/README.md). That fixes the joint
mix of region, sex, age band, self-reported general health and occupation to
real published proportions.

Everything after that is synthetic and ILLUSTRATIVE, to be replaced in the
full simulation by published sources (OHID Fingertips prevalence, ONS smoking
habits, IMD 2025 by small area, NHANES-derived risk effects):

* deprivation decile: drawn uniformly (true for England as a whole by
  construction, not by region);
* smoking, BMI, alcohol and medical conditions: rough rates that rise with
  worse self-reported health and with deprivation;
* non-disclosure: a few applicants leave a condition off their application,
  either carelessly or deliberately. This hidden truth is held by the
  simulated world, never by the company, and comes out at claim time.

The same seed always gives the same people.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from ..schema import Applicant, CoverRequest, HealthDeclaration, MedicalCondition
from .generator import CONDITIONS, FIRST, LAST

SEED_TABLE = Path(__file__).resolve().parent.parent / "data" / "census_seed.csv"

REGIONS = {
    "E12000001": "North East", "E12000002": "North West", "E12000003": "Yorkshire and The Humber",
    "E12000004": "East Midlands", "E12000005": "West Midlands", "E12000006": "East of England",
    "E12000007": "London", "E12000008": "South East", "E12000009": "South West",
}
# illustrative outward postcodes per region, for display only
POSTCODES = {
    "E12000001": ["NE1", "SR1", "DH1"], "E12000002": ["M1", "L1", "PR1"], "E12000003": ["LS1", "S1", "HU1"],
    "E12000004": ["NG1", "LE1", "DE1"], "E12000005": ["B2", "CV1", "WV1"], "E12000006": ["CB1", "NR1", "CM1"],
    "E12000007": ["SW1A", "E1", "N1"], "E12000008": ["RG1", "BN1", "OX1"], "E12000009": ["BS1", "EX1", "PL1"],
}
AGE_BANDS = {"2": (18, 24), "3": (25, 34), "4": (35, 44), "5": (45, 54), "6": (55, 64)}
SEX = {"1": "F", "2": "M"}  # Census 2021 sex classification: 1 Female, 2 Male
# Census general health: 1 very good ... 5 very bad. Illustrative multiplier on condition prevalence.
HEALTH_FACTOR = {"1": 0.5, "2": 1.0, "3": 2.0, "4": 3.5, "5": 5.0}
# SOC 2020 major group (occupation_10a) -> illustrative insurance occupation class 1 (office) to 4 (hazardous)
OCCUPATION_CLASS = {"-8": 1, "1": 1, "2": 1, "3": 1, "4": 1, "7": 1, "6": 2, "9": 3, "5": 3, "8": 3}
NON_DISCLOSURE_RATE = 0.05  # of applicants with at least one condition


@dataclass(frozen=True)
class SimPerson:
    applicant: Applicant
    cover: CoverRequest
    declared: HealthDeclaration  # what they tell the company
    true_health: HealthDeclaration  # what is really in their medical record
    census_health: str  # self-reported general health, 1 very good to 5 very bad
    non_disclosure: str | None  # None, "careless" or "deliberate"
    omitted: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def seed_table() -> tuple[list[tuple[str, ...]], list[int]]:
    with SEED_TABLE.open() as f:
        rows = list(csv.DictReader(f))
    keys = [(r["region"], r["sex"], r["resident_age_7d"], r["health_in_general"], r["occupation_10a"])
            for r in rows]
    return keys, [int(r["count"]) for r in rows]


def sim_person(rng: random.Random, n: int, today: str) -> SimPerson:
    keys, weights = seed_table()
    region, sex, band, health, occ = rng.choices(keys, weights)[0]
    lo, hi = AGE_BANDS[band]
    age = rng.randint(lo, hi)
    imd = rng.randint(1, 10)
    dob = date.fromisoformat(today) - timedelta(days=int(age * 365.25) + rng.randint(1, 360))
    first, last = rng.choice(FIRST), rng.choice(LAST)
    applicant = Applicant(
        applicant_id=f"SYN{n:06d}", first_name=first, last_name=last, date_of_birth=dob.isoformat(),
        postcode=rng.choice(POSTCODES[region]), occupation_class=OCCUPATION_CLASS[occ],
        email=f"{first.lower()}.{last.lower()}.{n}@example.invalid", synthetic=True,
        sex=SEX[sex], region=region, imd_decile=imd,
    )
    max_term = max(5, min(40, 79 - age))
    cover = CoverRequest(
        sum_assured=rng.choice([50_000, 100_000, 150_000, 200_000, 250_000, 300_000, 400_000, 500_000,
                                750_000, 1_000_000]),
        term_years=rng.randint(5, max_term),
    )
    hf = HEALTH_FACTOR[health]
    deprivation = 1.5 - 0.1 * (imd - 1)  # 1.5 in the most deprived decile, 0.6 in the least
    height = rng.gauss(164 if sex == "1" else 177, 7)
    bmi = max(16.0, rng.gauss(26 + 1.2 * (hf - 1) + 0.8 * (deprivation - 1), 4.5))
    conditions = tuple(
        MedicalCondition(code, years_since_diagnosis=rng.randint(0, 15), controlled=rng.random() < ctrl)
        for code, prev, ctrl in CONDITIONS
        if rng.random() < prev * hf * (0.5 + age / 50)
    )
    true_health = HealthDeclaration(
        height_cm=round(height, 1),
        weight_kg=round(bmi * (height / 100) ** 2, 1),
        smoker=rng.random() < min(0.6, 0.12 * deprivation * (1.3 if hf >= 2 else 1.0)),
        units_alcohol_per_week=max(0, int(rng.gauss(10, 10))),
        conditions=conditions,
        family_history_early_heart_disease=rng.random() < 0.08,
    )
    declared, kind, omitted = true_health, None, ()
    if conditions and rng.random() < NON_DISCLOSURE_RATE:
        dropped = rng.choice(conditions)
        kind = rng.choice(["careless", "deliberate"])
        omitted = (dropped.code,)
        declared = replace(true_health, conditions=tuple(c for c in conditions if c is not dropped))
    return SimPerson(applicant, cover, declared, true_health, health, kind, omitted)


def census_population(n: int, seed: int = 1, today: str = "2027-01-01", start: int = 1) -> list[SimPerson]:
    rng = random.Random(seed)
    return [sim_person(rng, start + i, today) for i in range(n)]


BUYER_AGE_BANDS = {"18-24": (18, 24), "25-34": (25, 34), "35-44": (35, 44), "45-54": (45, 54), "55-64": (55, 64)}


def buyer_propensity(person: SimPerson, today: str) -> float:
    """Relative chance that this person is a life-cover buyer, from FCA Financial Lives 2024
    holding rates by sex, age band and deprivation decile, treated as independent effects
    (an assumption: the FCA does not publish the joint table)."""
    from ..data import life_cover_holding

    h = life_cover_holding()
    a = person.applicant
    born = date.fromisoformat(a.date_of_birth)
    t = date.fromisoformat(today)
    age = t.year - born.year - ((t.month, t.day) < (born.month, born.day))
    band = next((k for k, (lo, hi) in BUYER_AGE_BANDS.items() if lo <= age <= hi), "55-64" if age > 64 else "18-24")
    return h["sex"][a.sex] * h["age_band"][band] * h["imd_decile"][str(a.imd_decile)]


def buyer_population(n: int, seed: int = 1, today: str = "2027-01-01", start: int = 1) -> list[SimPerson]:
    """People who come to buy life cover: census-shaped people, kept in proportion to how often
    people like them hold life cover. Older, less deprived people are more likely to apply."""
    from ..data import life_cover_holding

    h = life_cover_holding()
    top = max(h["sex"].values()) * max(h["age_band"].values()) * max(h["imd_decile"].values())
    rng, keep = random.Random(seed), random.Random(seed * 31 + 7)
    out: list[SimPerson] = []
    while len(out) < n:
        p = sim_person(rng, start + len(out), today)
        if keep.random() < buyer_propensity(p, today) / top:
            out.append(p)
    return out
