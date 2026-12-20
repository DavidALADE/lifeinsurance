"""Hard limits and human sign-off gates.

These are enforced by the Orchestrator in code. Agents cannot change them and
nothing an agent outputs can override them. Values are the blueprint's starting
assumptions for the simulation; they get tuned from simulation results.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Limits:
    auto_accept_max_sum_assured: int = 500_000  # above this, Chief Underwriting Officer signs
    max_sum_assured: int = 2_000_000  # product maximum
    min_term_years: int = 5
    max_term_years: int = 40
    min_entry_age: int = 18
    max_entry_age: int = 65
    max_expiry_age: int = 80
    max_rating_multiplier: float = 3.0  # above this the case must be referred
    claim_auto_pay_max: int = 250_000  # claims above this are signed by a Claims manager
    complaint_deadline_days: int = 56  # FCA DISP: final response within 8 weeks
    min_solvency_ratio: float = 1.5  # risk appetite: own funds at least 150% of SCR
    max_cash_weight: float = 0.20  # investment mandate: at most 20% in cash
    min_cash_weight: float = 0.02  # investment mandate: keep at least 2% liquid


LIMITS = Limits()


@dataclass(frozen=True)
class Gate:
    name: str
    signer_role: str
    why: str


# Sign-off gates from the blueprint's "Human sign-off points" table.
GATES = MappingProxyType({
    g.name: g
    for g in [
        Gate("health_based_adverse_decision", "Underwriter",
             "UK GDPR: significant decisions based on health data need meaningful human review"),
        Gate("large_sum_assured", "Chief Underwriting Officer",
             "Sum assured above the auto-accept limit"),
        Gate("underwriting_referral", "Underwriter",
             "Outside the underwriting manual; an underwriter decides"),
        Gate("vulnerable_customer", "Customer care lead",
             "Consumer Duty: tailored support for a vulnerable customer"),
        Gate("claim_decision", "Claims manager",
             "Claim declines and large claims are signed by a person"),
        Gate("complaint_rejection", "Complaints handler",
             "A final response that rejects a complaint is signed by a person"),
        Gate("investment_outside_mandate", "Chief Investment Officer",
             "Prudent Person Principle: trades outside the mandate need the CIO"),
        Gate("basis_change", "Chief Actuary",
             "Rating basis changes are owned by the Chief Actuary and signed before use"),
        Gate("regulatory_return", "Chief Finance Officer",
             "Senior Managers attest to every regulatory return before submission"),
        Gate("month_end_close", "Chief Finance Officer",
             "The books close only when every check passes; anything left unexplained is signed by the CFO"),
        Gate("suspense_decision", "Finance manager",
             "Money nobody could match for 30 days: a person decides whether to refund it or keep looking"),
        Gate("lapse_flagged_customer", "Customer care lead",
             "FCA ICOBS 2.7 and Consumer Duty: a customer showing signs of difficulty never loses cover without a person"),
        Gate("credit_control_exception", "Credit control manager",
             "Support beyond the published rules (a holiday over 3 months, or a second within 12 months)"),
        Gate("invoice_over_5k", "Finance manager",
             "Approval limits: a supplier invoice over £5,000 is signed by a Finance manager"),
        Gate("invoice_over_25k", "Chief Finance Officer",
             "Approval limits: a supplier invoice over £25,000 is signed by the CFO"),
        Gate("invoice_exception", "Finance manager",
             "An invoice outside its contract or budget, or from a business with no contract, is decided by a person"),
        Gate("supplier_bank_change", "Finance manager",
             "Mandate fraud: a supplier's bank details change only after a call back on the number on file"),
        Gate("large_claim_second_signature", "Senior claims handler",
             "Four eyes: a claim over £250,000 is signed by a second Claims person, not the one who decided it"),
        Gate("capital_step", "Chief Finance Officer",
             "Capital ladder: each move up or down the ladder is proposed to the CFO first"),
        Gate("capital_step_board", "Board",
             "Capital ladder: the board approves each move before its actions happen"),
        Gate("reinsurance_choice", "Chief Actuary",
             "The yearly reinsurance choice is signed by the Chief Actuary"),
        Gate("reinsurance_choice_cfo", "Chief Finance Officer",
             "The yearly reinsurance choice is also signed by the CFO, a different person"),
    ]
})
