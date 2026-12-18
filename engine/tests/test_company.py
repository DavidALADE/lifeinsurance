import json

import pytest

from insurer.agents.pricing import annual_premium
from insurer.ledger import Ledger, verify_entries, verify_file
from insurer.orchestrator import Halted, Orchestrator, ReviewError
from insurer.schema import Applicant, CaseStatus, CoverRequest, HealthDeclaration, MedicalCondition
from insurer.synth.generator import population
from insurer.vault import VaultAccessDenied

TODAY = "2027-01-01"


def person(dob="1990-05-17", occupation=1, first="Alex", last="Example"):
    return Applicant("T1", first, last, dob, "SW1A", occupation, "t@example.invalid")


def healthy(**kw):
    base = dict(height_cm=175, weight_kg=72, smoker=False, units_alcohol_per_week=6)
    base.update(kw)
    return HealthDeclaration(**base)


@pytest.fixture
def company():
    return Orchestrator(today=TODAY)


# ---- customer journey ------------------------------------------------------

def test_healthy_applicant_gets_quote_and_policy(company):
    case = company.submit(person(), CoverRequest(250_000, 25), healthy())
    assert case.status is CaseStatus.QUOTED
    assert case.artefacts["underwriting"]["outcome"] == "accept"
    assert case.artefacts["pricing"]["monthly_premium_gbp"] >= 5
    company.accept_quote(case.case_id)
    assert case.status is CaseStatus.POLICY_ISSUED
    assert case.artefacts["onboarding"]["cancellation_window_ends"] == "2027-01-31"


def test_out_of_range_request_is_withdrawn(company):
    case = company.submit(person(dob="1950-01-01"), CoverRequest(250_000, 25), healthy())
    assert case.status is CaseStatus.WITHDRAWN


def test_sanctions_match_stops_policy(company):
    case = company.submit(person(first="Test", last="Sanctioned"), CoverRequest(100_000, 10), healthy())
    company.accept_quote(case.case_id)
    assert case.status is CaseStatus.WITHDRAWN


def test_smoker_pays_more():
    assert annual_premium(40, 20, 200_000, 1.0, True) > annual_premium(40, 20, 200_000, 1.0, False)


def test_premium_has_no_sex_input():
    import inspect
    assert "sex" not in inspect.signature(annual_premium).parameters


# ---- human sign-off gates ----------------------------------------------------

def test_health_based_decline_waits_for_a_human(company):
    h = healthy(conditions=(MedicalCondition("CANCER_HISTORY", 2),))
    case = company.submit(person(), CoverRequest(100_000, 20), h)
    assert case.status is CaseStatus.PENDING_HUMAN
    assert case.pending_gate == "health_based_adverse_decision"
    company.review(case.case_id, "Jo Bloggs", "Underwriter", approve=True, note="agree")
    assert case.status is CaseStatus.POSTPONED


def test_human_can_override_adverse_decision(company):
    h = healthy(conditions=(MedicalCondition("CANCER_HISTORY", 2),))
    case = company.submit(person(), CoverRequest(100_000, 20), h)
    company.review(case.case_id, "Jo Bloggs", "Underwriter", approve=False, rating_multiplier=2.0)
    assert case.status is CaseStatus.QUOTED
    assert case.artefacts["underwriting"]["decided_by"] == "Jo Bloggs"


def test_wrong_role_cannot_sign(company):
    case = company.submit(person(), CoverRequest(900_000, 20), healthy())
    assert case.pending_gate == "large_sum_assured"
    with pytest.raises(ReviewError):
        company.review(case.case_id, "Sam", "Underwriter", approve=True)
    assert case.status is CaseStatus.PENDING_HUMAN
    company.review(case.case_id, "Kim", "Chief Underwriting Officer", approve=True)
    assert case.status is CaseStatus.QUOTED


def test_rating_override_cannot_break_hard_limit(company):
    case = company.submit(person(), CoverRequest(100_000, 20), healthy(units_alcohol_per_week=60))
    assert case.pending_gate == "underwriting_referral"
    with pytest.raises(ReviewError):
        company.review(case.case_id, "Jo", "Underwriter", approve=True, rating_multiplier=9.0)


def test_kill_switch_stops_new_business(company):
    company.halt("CEO", "testing the kill switch")
    with pytest.raises(Halted):
        company.submit(person(), CoverRequest(100_000, 20), healthy())
    company.resume("CEO")
    assert company.submit(person(), CoverRequest(100_000, 20), healthy()).status is CaseStatus.QUOTED


# ---- health vault --------------------------------------------------------------

def test_only_permitted_agents_read_health_data(company):
    case = company.submit(person(), CoverRequest(100_000, 20), healthy())
    with pytest.raises(VaultAccessDenied):
        company.vault.get("pricing", case.case_id, case.health_ref, "curiosity")
    assert company.ledger.for_case(case.case_id)[-1]["event"] == "vault.denied"


def test_ledger_never_holds_raw_health_answers(company):
    company.submit(person(), CoverRequest(100_000, 20), healthy(weight_kg=81.7))
    text = json.dumps(list(company.ledger))
    assert "81.7" not in text and "weight_kg" not in text and "height_cm" not in text


# ---- ledger and third-party testability -----------------------------------------

def test_ledger_detects_tampering(company):
    company.submit(person(), CoverRequest(100_000, 20), healthy())
    entries = [dict(e) for e in company.ledger]
    assert verify_entries(entries).ok
    entries[2] = {**entries[2], "actor": "someone_else"}
    assert not verify_entries(entries).ok
    assert not verify_entries(entries[:1] + entries[2:]).ok


def test_ledger_file_round_trip(tmp_path):
    path = tmp_path / "ledger.jsonl"
    company = Orchestrator(ledger=Ledger(path), today=TODAY)
    company.submit(person(), CoverRequest(100_000, 20), healthy())
    assert verify_file(path).ok
    again = Orchestrator(ledger=Ledger(path), today=TODAY)
    assert again.submit(person(), CoverRequest(100_000, 20), healthy()).case_id == "C000002"


def test_replay_matches(company):
    for a, c, h in population(30, seed=7, today=TODAY):
        case = company.submit(a, c, h)
        assert company.replay(case.case_id)["match"]


def test_same_seed_same_outcomes():
    def run():
        o = Orchestrator(today=TODAY)
        return [(o.submit(a, c, h).status, o.cases[f"C{i + 1:06d}"].artefacts.get("pricing"))
                for i, (a, c, h) in enumerate(population(50, seed=3, today=TODAY))]
    assert run() == run()


def test_every_agent_decision_names_owner_and_version(company):
    for a, c, h in population(20, seed=11, today=TODAY):
        company.submit(a, c, h)
    for e in company.ledger:
        if e["event"] == "agent.decision":
            assert e["version"] and e["payload"]["owner"].startswith("SMF")


def test_condition_outside_manual_is_postponed_not_priced(company):
    # David's test on 18 Dec: a condition outside the manual (typed as "Other") was accepted at the manual's
    # BMI-only rating. The simulated Underwriter now postpones it until there is medical evidence.
    from insurer.agents.underwriting import simulated_referral
    h = healthy(weight_kg=93, conditions=(MedicalCondition("OTHER", 3),))
    case = company.submit(person(), CoverRequest(350_000, 30), h)
    assert case.pending_gate == "underwriting_referral"
    uw = case.artefacts["underwriting"]
    assert uw["medical_evidence_needed"] is True
    approve, rm, postpone = simulated_referral(uw)
    assert (approve, rm, postpone) == (False, None, True)
    company.review(case.case_id, "Underwriter (simulated)", "Underwriter", approve=approve, rating_multiplier=rm,
                   postpone=postpone, actor_type="simulated_human")
    assert case.status is CaseStatus.POSTPONED


def test_ordinary_referral_still_priced_and_postpone_needs_a_referral(company):
    from insurer.agents.underwriting import simulated_referral
    case = company.submit(person(), CoverRequest(100_000, 20), healthy(units_alcohol_per_week=60))
    assert case.pending_gate == "underwriting_referral"
    assert "medical_evidence_needed" not in case.artefacts["underwriting"]
    assert simulated_referral(case.artefacts["underwriting"])[0] is True
    with pytest.raises(ReviewError):
        company.review(case.case_id, "Jo", "Underwriter", approve=True, postpone=True)
