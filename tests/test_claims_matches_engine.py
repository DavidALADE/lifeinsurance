"""The website's claims rules must decide every claim as the engine's Claims agent does.

Scripted claims (tests/fixtures/scripted_claims.json) cover a clean claim, careless
non-disclosure that would have meant a higher price, the same price, or no cover,
a condition the GP had discussed (careless, flagged for the Claims manager), a death outside the term, and a claim large enough to need
the Claims manager. 1,500 random claims then check the two implementations agree.
"""

import json
import random
import subprocess
from pathlib import Path

from insurer.agents.base import AgentContext
from insurer.agents.claims import ClaimsAgent
from insurer.limits import LIMITS
from insurer.schema import Applicant, Case, CoverRequest

ROOT = Path(__file__).resolve().parents[1]
RB = json.loads((ROOT / "site" / "data" / "rating-basis.json").read_text())
CASES = json.loads((ROOT / "tests" / "fixtures" / "scripted_claims.json").read_text())
CODES = ["ASTHMA", "HYPERTENSION", "T2_DIABETES", "DEPRESSION", "CANCER_HISTORY", "HEART_ATTACK", "OTHER"]


class Vault:
    def __init__(self, record):
        self.record = record

    def get(self, agent, case_id, key, purpose):
        return self.record


def summary(declared):
    # As the engine's Medical Intake agent stores it: BMI to one decimal place.
    return {"bmi": round(declared["weight_kg"] / (declared["height_cm"] / 100) ** 2, 1),
            "units_alcohol_per_week": declared["units_alcohol_per_week"], "conditions": declared["conditions"],
            "family_history_early_heart_disease": declared["family_history_early_heart_disease"]}


def engine(c):
    p = c["policy"]
    pol = {**p, "policy_id": "P1", "basis": RB["basis"], "occupation_class": c["declared"]["occupation_class"]}
    applicant = Applicant(applicant_id="A1", first_name="Sam", last_name="Example", date_of_birth="1990-01-01",
                          postcode="LS1 4AP", occupation_class=1, email="sam@example.com")
    case = Case(case_id="C1", applicant=applicant, cover=CoverRequest(sum_assured=p["sum_assured"], term_years=p["term_years"]),
                health_ref="hv_1")
    ctx = AgentContext(vault=Vault(summary(c["declared"])), today=c["date_of_death"],
                       inputs={"policy": pol, "notification": {"date_of_death": c["date_of_death"]}, "evidence": c["evidence"]})
    r = ClaimsAgent().run(case, ctx)
    return {"decision": r.output["decision"], "amount_gbp": r.output["amount_gbp"],
            "premium_refund_gbp": r.output["premium_refund_gbp"], "reasons": list(r.reasons), "gate": r.needs_human}


def website(cases):
    out = subprocess.run(["node", str(ROOT / "tests" / "claims_cli.js")], input=json.dumps(cases),
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_scripted_claims_reach_the_expected_decision():
    web = website(CASES)
    assert web["version"] == ClaimsAgent.version
    assert web["auto_pay_max"] == LIMITS.claim_auto_pay_max
    decisions = set()
    for c, w in zip(CASES, web["results"]):
        e = engine(c)
        assert w == e, c["id"]
        assert w["decision"] == c["expected"]["decision"], c["id"]
        assert w["gate"] == c["expected"]["gate"], c["id"]
        decisions.add(w["decision"])
    # avoid_keep_premiums is reached only by a Claims manager's finding (CIDRA s.5(4)), never by the rules alone.
    assert decisions == {"pay_full", "pay_proportionate", "avoid_refund_premiums", "decline_not_covered"}


def random_case(rng):
    conds = [{"code": code, "years_since_diagnosis": rng.randint(0, 20), "controlled": rng.random() < 0.7}
             for code in rng.sample(CODES, rng.choice([0, 0, 1, 2]))]
    declared = {"height_cm": rng.choice([160, 165.5, 170, 175.2, 180, 188]), "weight_kg": rng.choice([55, 70, 82.3, 95, 110, 130]),
                "units_alcohol_per_week": rng.choice([0, 6, 14, 30, 60]), "occupation_class": rng.randint(1, 4),
                "family_history_early_heart_disease": rng.random() < 0.15, "conditions": conds}
    on_record = [{"code": c["code"], "years_before_application": c["years_since_diagnosis"],
                  "years_since_diagnosis_at_application": c["years_since_diagnosis"], "controlled": c["controlled"],
                  "discussed_with_patient": False} for c in conds]
    kind = rng.choice(["matches", "careless", "careless", "deliberate"])
    if kind != "matches":
        extra = rng.choice([c for c in CODES if c not in {x["code"] for x in conds}])
        y = rng.randint(0, 15)
        on_record.append({"code": extra, "years_before_application": y, "years_since_diagnosis_at_application": y,
                          "controlled": rng.random() < 0.6, "discussed_with_patient": kind == "deliberate"})
    term = rng.randint(5, 35)
    policy = {"start_date": "2027-01-01", "end_date": f"{2027 + term}-01-01", "status": rng.choice(["in_force"] * 9 + ["lapsed"]),
              "sum_assured": rng.choice([50000, 125000, 250000, 400000, 750000]), "term_years": term,
              "age_next_birthday": rng.randint(19, 60), "rating_multiplier": rng.choice([1.0, 1.0, 1.25, 1.5, 2.0]),
              "smoker": rng.random() < 0.2, "premiums_paid_gbp": round(rng.uniform(0, 900), 2)}
    dod = rng.choice(["2026-12-01", "2027-06-15", "2028-03-01", f"{2027 + term}-06-01"])
    return {"policy": policy, "date_of_death": dod, "declared": declared, "evidence": {"conditions_on_record": on_record}}


def test_random_claims_match_engine():
    rng = random.Random(6)
    cases = [random_case(rng) for _ in range(1500)]
    for c, w in zip(cases, website(cases)["results"]):
        assert w == engine(c), c
