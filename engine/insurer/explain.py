"""Plain-English explanations of agent reason codes, for customers and testers."""

from __future__ import annotations

from typing import Any

PHRASES = {
    "ELIGIBLE": "The cover you asked for fits the product rules.",
    "PRODUCT_NOT_OFFERED": "We only offer level term life cover at the moment.",
    "ENTRY_AGE_OUT_OF_RANGE": "You need to be between 18 and 65 to apply.",
    "TERM_OUT_OF_RANGE": "The cover term must be between 5 and 40 years.",
    "EXPIRY_AGE_TOO_HIGH": "Cover must end by your 80th birthday.",
    "SUM_ASSURED_OUT_OF_RANGE": "The amount of cover must be between £10,000 and £2,000,000.",
    "SUMMARY_STORED_IN_VAULT": "Your health answers were stored securely and summarised for underwriting.",
    "STANDARD_RISK": "Your health answers put you in our standard risk group.",
    "RATING_ABOVE_MAXIMUM": "Taken together, the health factors are beyond what we can cover.",
    "SANCTIONS_MATCH": "We could not complete our identity checks.",
}

PREFIXES = {
    "BMI_": "Your height and weight (BMI) affected the price.",
    "ALCOHOL_": "Your alcohol intake affected the price.",
    "ASTHMA": "Your asthma was taken into account.",
    "HYPERTENSION": "Your blood pressure was taken into account.",
    "T2_DIABETES": "Your diabetes was taken into account.",
    "DEPRESSION": "Your mental health history was taken into account.",
    "CANCER_": "Your cancer history was taken into account.",
    "HEART_ATTACK": "Your heart history was taken into account.",
    "FAMILY_HISTORY": "Your family's heart history was taken into account.",
    "OCCUPATION_": "Your job's risk level affected the price.",
    "SMOKER_RATES": "You are priced at smoker rates.",
    "NON_SMOKER_RATES": "You are priced at non-smoker rates.",
    "AGE_NEXT_BIRTHDAY_": "Your age affects the price.",
    "RATING_x": "Any health loading is applied to the base price.",
    "UNKNOWN_CONDITION_": "A condition outside our manual needs an underwriter to look at it.",
    "ID_CHECK": "Identity checks passed (simulated).",
    "SANCTIONS_CLEAR": "Sanctions checks passed (simulated).",
}


def explain(code: str) -> str:
    base = code.split(":")[0]
    if base in PHRASES:
        return PHRASES[base]
    for prefix, text in PREFIXES.items():
        if base.startswith(prefix):
            return text
    return base.replace("_", " ").capitalize() + "."


def explain_case(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Turn a case's ledger entries into a readable timeline."""
    steps = []
    for e in entries:
        p = e["payload"]
        if e["event"] == "agent.decision":
            steps.append({"who": e["actor"], "kind": "agent", "version": e["version"],
                          "said": sorted({explain(r) for r in p["reasons"]}), "reasons": p["reasons"]})
        elif e["event"] == "gate.opened":
            steps.append({"who": "orchestrator", "kind": "gate",
                          "said": [f"Waiting for a {p['signer_role']} to sign off ({p['gate']})."]})
        elif e["event"] == "human.review":
            verdict = "approved" if p["approve"] else "did not approve"
            steps.append({"who": e["actor"], "kind": "human",
                          "said": [f"{p['role']} {verdict} at {p['gate']}. {p['note']}".strip()]})
        elif e["event"] == "case.closed":
            steps.append({"who": "orchestrator", "kind": "outcome", "said": [p["reason"].capitalize() + "."]})
        elif e["event"] == "case.quoted":
            steps.append({"who": "orchestrator", "kind": "outcome",
                          "said": [f"Quote: £{p['quote']['monthly_premium_gbp']:.2f} a month."]})
    return steps
