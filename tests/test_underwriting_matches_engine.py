"""The website's underwriting manual must give the engine's decision on every case.

50 scripted applications cover every outcome (accept, rate up, refer, postpone,
decline, and cover large enough to need the Chief Underwriting Officer). Their
expected decisions are written out by hand in tests/fixtures, so both the engine
and the website are checked against the published manual, not just each other.
A further 3,000 random applications check the two implementations agree.
"""

import json
import random
import subprocess
from pathlib import Path

from insurer.agents.underwriting import manual_rating, needs_medical_evidence, simulated_referral
from insurer.limits import LIMITS

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "tests" / "fixtures" / "scripted_applications.json").read_text())
CODES = ["ASTHMA", "HYPERTENSION", "T2_DIABETES", "DEPRESSION", "CANCER_HISTORY", "HEART_ATTACK", "OTHER"]


def engine(a):
    # BMI as the engine's Medical Intake agent records it (insurer/agents/medical_intake.py): one decimal place.
    h = {"bmi": round(a["weight_kg"] / (a["height_cm"] / 100) ** 2, 1), "units_alcohol_per_week": a["units_alcohol_per_week"],
         "conditions": a["conditions"], "family_history_early_heart_disease": a["family_history_early_heart_disease"]}
    outcome, multiplier, reasons = manual_rating(h, a["occupation_class"])
    return {"outcome": outcome, "rating_multiplier": multiplier, "reasons": reasons}


def website(apps):
    out = subprocess.run(["node", str(ROOT / "tests" / "underwriting_cli.js")], input=json.dumps(apps),
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_fifty_scripted_applications_cover_every_outcome():
    assert len(CASES) == 50
    outcomes = {c["expected"]["outcome"] for c in CASES}
    assert outcomes == {"accept", "rate_up", "refer", "postpone", "decline"}
    assert {c["expected"]["gate"] for c in CASES} >= {"health_based_adverse_decision", "underwriting_referral", "large_sum_assured"}


def test_engine_gives_the_expected_decision():
    for c in CASES:
        e = engine(c["application"])
        assert (e["outcome"], e["rating_multiplier"]) == (c["expected"]["outcome"], c["expected"]["rating_multiplier"]), c["id"]


def test_website_gives_the_expected_decision_and_sign_off():
    web = website([c["application"] for c in CASES])
    for c, w in zip(CASES, web):
        exp = c["expected"]
        assert (w["outcome"], w["rating_multiplier"], w["gate"], w["after_sign_off"]) == \
            (exp["outcome"], exp["rating_multiplier"], exp["gate"], exp["after_sign_off"]), c["id"]
        assert w["reasons"] == engine(c["application"])["reasons"], c["id"]


def test_website_and_engine_agree_on_random_applications():
    rng = random.Random(2026)
    apps = []
    for _ in range(3000):
        apps.append({
            "height_cm": rng.randint(150, 200), "weight_kg": round(rng.uniform(40, 170), 1), "smoker": rng.random() < 0.2,
            "units_alcohol_per_week": rng.randint(0, 70),
            "conditions": [{"code": code, "years_since_diagnosis": rng.randint(0, 12), "controlled": rng.random() < 0.6}
                           for code in rng.sample(CODES, rng.randint(0, 3))],
            "family_history_early_heart_disease": rng.random() < 0.15, "occupation_class": rng.randint(1, 4),
            "sum_assured": rng.choice([50_000, 250_000, 750_000]),
        })
    for a, w in zip(apps, website(apps)):
        e = engine(a)
        assert (w["outcome"], w["rating_multiplier"], w["reasons"]) == (e["outcome"], e["rating_multiplier"], e["reasons"]), a
        assert w["rating_multiplier"] <= LIMITS.max_rating_multiplier or w["outcome"] in ("decline", "refer", "postpone")
        if e["outcome"] == "refer":  # the simulated Underwriter signs the referral the same way on both
            uw = {"rating_multiplier": e["rating_multiplier"],
                  **({"medical_evidence_needed": True} if needs_medical_evidence(e["reasons"]) else {})}
            approve, rm, postpone = simulated_referral(uw)
            after = "postpone" if postpone else ("decline" if not approve else ("rate_up" if rm > 1 else "accept"))
            assert w["after_sign_off"] == after, a
