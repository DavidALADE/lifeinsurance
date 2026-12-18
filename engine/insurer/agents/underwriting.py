"""Underwriting Agent: applies a simple, published underwriting manual.

The manual below is ILLUSTRATIVE ONLY. It is not medical or actuarial advice
and is not based on real insurer experience. It exists so the pipeline can run
end to end and be tested in public. Points are extra mortality in percent:
+100 points doubles the base mortality rate.
"""

from __future__ import annotations

from ..limits import LIMITS
from ..schema import Case, UnderwritingOutcome
from .base import Agent, AgentContext

MANUAL_VERSION = "ILLUSTRATIVE-MANUAL-0.1"

# condition code -> rule(years_since_diagnosis, controlled) -> (points | "refer" | "postpone" | "decline", reason)
def _condition_rule(code: str, years: int, controlled: bool):
    if code == "ASTHMA":
        return (0, "ASTHMA") if controlled else (50, "ASTHMA_UNCONTROLLED")
    if code == "HYPERTENSION":
        return (25, "HYPERTENSION_CONTROLLED") if controlled else (75, "HYPERTENSION_UNCONTROLLED")
    if code == "T2_DIABETES":
        return (75, "T2_DIABETES_CONTROLLED") if controlled else ("refer", "T2_DIABETES_UNCONTROLLED")
    if code == "DEPRESSION":
        return (0, "DEPRESSION_HISTORY") if years >= 2 else (25, "DEPRESSION_RECENT")
    if code == "CANCER_HISTORY":
        if years < 5:
            return ("postpone", "CANCER_WITHIN_5_YEARS")
        return (50, "CANCER_OVER_5_YEARS")
    if code == "HEART_ATTACK":
        if years < 1:
            return ("postpone", "HEART_ATTACK_WITHIN_1_YEAR")
        return (150, "HEART_ATTACK_HISTORY")
    return ("refer", f"UNKNOWN_CONDITION_{code}")


def manual_rating(h: dict, occupation_class: int):
    """Apply the manual to a structured health summary.

    Returns (outcome, rating_multiplier, reasons). Also used by the Claims
    Agent to work out what underwriting would have done with the full facts."""
    points, reasons, hard = 0, [], []

    bmi = h["bmi"]
    if bmi >= 40:
        hard.append(("refer", "BMI_40_PLUS"))
    elif bmi >= 35:
        points += 75; reasons.append("BMI_35_40:+75")
    elif bmi >= 30:
        points += 25; reasons.append("BMI_30_35:+25")
    elif bmi < 18.5:
        points += 25; reasons.append("BMI_UNDER_18_5:+25")

    units = h["units_alcohol_per_week"]
    if units > 50:
        hard.append(("refer", "ALCOHOL_OVER_50_UNITS"))
    elif units > 35:
        points += 50; reasons.append("ALCOHOL_35_50_UNITS:+50")

    for c in h["conditions"]:
        verdict, reason = _condition_rule(c["code"], c["years_since_diagnosis"], c["controlled"])
        if isinstance(verdict, int):
            points += verdict; reasons.append(f"{reason}:+{verdict}")
        else:
            hard.append((verdict, reason))

    if h["family_history_early_heart_disease"]:
        points += 25; reasons.append("FAMILY_HISTORY_HEART:+25")
    if occupation_class == 4:
        points += 50; reasons.append("OCCUPATION_CLASS_4:+50")

    multiplier = round(1 + points / 100, 2)
    severity = {"postpone": 3, "refer": 2, "decline": 4}
    if hard:
        verdict, _ = max(hard, key=lambda v: severity[v[0]])
        outcome = UnderwritingOutcome(verdict)
        reasons += [r for _, r in hard]
    elif multiplier > LIMITS.max_rating_multiplier:
        outcome = UnderwritingOutcome.DECLINE
        reasons.append("RATING_ABOVE_MAXIMUM")
    elif multiplier > 1:
        outcome = UnderwritingOutcome.RATE_UP
    else:
        outcome = UnderwritingOutcome.ACCEPT
    return outcome.value, multiplier, reasons


def needs_medical_evidence(reasons) -> bool:
    """True when a condition outside the manual was declared (reason UNKNOWN_CONDITION_*)."""
    return any(str(r).startswith("UNKNOWN_CONDITION_") for r in reasons or [])


def simulated_referral(uw: dict) -> tuple[bool, float | None, bool]:
    """What the labelled simulated Underwriter does with a referral: (approve, rating_multiplier, postpone).
    A condition outside the manual is postponed for medical evidence, never priced at the manual's rating;
    otherwise accept at the manual's rating if within the maximum, else decline. Same as
    simulatedReferralDecision() in the website's site/js/underwriting.js."""
    from ..limits import LIMITS
    if uw.get("medical_evidence_needed"):
        return False, None, True
    rm = uw.get("rating_multiplier")
    ok = rm is not None and rm <= LIMITS.max_rating_multiplier
    return ok, (rm if ok else None), False


class UnderwritingAgent(Agent):
    name = "underwriting"
    version = "0.1.1"
    owner = "SMF23 Chief Underwriting Officer"

    def run(self, case: Case, ctx: AgentContext):
        h = ctx.read_health(self.name, case, purpose="underwriting decision")
        outcome, multiplier, reasons = manual_rating(h, case.applicant.occupation_class)
        gate = None
        if outcome in ("decline", "postpone"):
            gate = "health_based_adverse_decision"
        elif outcome == "refer":
            gate = "underwriting_referral"

        output = {
            "outcome": outcome,
            "rating_multiplier": multiplier,
            "smoker": h["smoker"],
            "manual": MANUAL_VERSION,
        }
        if needs_medical_evidence(reasons):
            # A condition outside the manual: the manual's points say nothing about it, so its rating can't be
            # trusted as the price. The underwriter postpones until there is medical evidence (0.1.1).
            output["medical_evidence_needed"] = True
        return self.result(output, reasons or ["STANDARD_RISK"], needs_human=gate)
