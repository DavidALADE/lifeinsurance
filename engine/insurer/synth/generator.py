"""Synthetic applicant generator.

Makes fictional UK applicants with plausible (not real) health histories. The
same seed always gives the same people, so anyone can reproduce a test run.
Prevalence figures are rough illustrations, not statistics.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from ..schema import Applicant, CoverRequest, HealthDeclaration, MedicalCondition

FIRST = ["Alex", "Sam", "Jordan", "Priya", "Tom", "Aisha", "Chen", "Olivia", "Kwame", "Freya",
         "Mohammed", "Isla", "Dylan", "Zara", "Ewan", "Grace", "Ravi", "Niamh", "Leo", "Amara"]
LAST = ["Smith", "Jones", "Patel", "Williams", "Okafor", "Brown", "Khan", "Taylor", "Evans", "Wilson",
        "Murphy", "Ali", "Campbell", "Davies", "Nguyen", "Hughes", "Begum", "Clarke", "Walker", "Reid"]
POSTCODES = ["SW1A", "M1", "B2", "LS1", "G1", "CF10", "BS1", "NE1", "EH1", "L1"]

# (code, prevalence, chance controlled)
CONDITIONS = [
    ("ASTHMA", 0.10, 0.85),
    ("HYPERTENSION", 0.12, 0.75),
    ("T2_DIABETES", 0.06, 0.70),
    ("DEPRESSION", 0.10, 0.90),
    ("CANCER_HISTORY", 0.03, 1.0),
    ("HEART_ATTACK", 0.015, 1.0),
]


def synthetic_applicant(rng: random.Random, n: int, today: str = "2027-01-01"):
    age = rng.randint(20, 62)
    dob = date.fromisoformat(today) - timedelta(days=int(age * 365.25) + rng.randint(1, 360))
    first, last = rng.choice(FIRST), rng.choice(LAST)
    applicant = Applicant(
        applicant_id=f"SYN{n:06d}",
        first_name=first,
        last_name=last,
        date_of_birth=dob.isoformat(),
        postcode=rng.choice(POSTCODES),
        occupation_class=rng.choices([1, 2, 3, 4], weights=[60, 25, 10, 5])[0],
        email=f"{first.lower()}.{last.lower()}.{n}@example.invalid",
        synthetic=True,
    )
    max_term = max(5, min(40, 80 - age - 1))
    cover = CoverRequest(
        sum_assured=rng.choice([50_000, 100_000, 150_000, 200_000, 250_000, 300_000, 400_000, 500_000, 750_000, 1_000_000]),
        term_years=rng.randint(5, max_term),
    )
    height = rng.gauss(171, 9)
    bmi = max(16.0, rng.gauss(27, 5))
    conditions = tuple(
        MedicalCondition(code, years_since_diagnosis=rng.randint(0, 15), controlled=rng.random() < ctrl)
        for code, prev, ctrl in CONDITIONS
        if rng.random() < prev * (0.5 + age / 50)
    )
    health = HealthDeclaration(
        height_cm=round(height, 1),
        weight_kg=round(bmi * (height / 100) ** 2, 1),
        smoker=rng.random() < 0.13,
        units_alcohol_per_week=max(0, int(rng.gauss(10, 10))),
        conditions=conditions,
        family_history_early_heart_disease=rng.random() < 0.08,
    )
    return applicant, cover, health


def population(n: int, seed: int = 1, today: str = "2027-01-01"):
    rng = random.Random(seed)
    return [synthetic_applicant(rng, i + 1, today) for i in range(n)]
