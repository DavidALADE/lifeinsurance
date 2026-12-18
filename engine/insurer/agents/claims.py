"""Claims Agent: validates a death claim, checks for non-disclosure, and decides payment.

The claim decision follows the published rules below, never a model. A model,
if configured, only drafts the letter to the family.

Non-disclosure follows the shape of the Consumer Insurance (Disclosure and
Representations) Act 2012 (CIDRA). This is a simplified illustration, not
legal advice:
* deliberate or reckless misrepresentation: the insurer may avoid the policy
  and keep the premiums. It is for the insurer to show that a misrepresentation
  was deliberate or reckless (CIDRA s.5(4)), so these rules never presume it:
  every undeclared condition is treated as careless, and a condition the GP had
  discussed with the person before they applied is flagged
  (GP_DISCUSSED_BEFORE_APPLYING) for the Claims manager, who alone may find it
  deliberate or reckless and record why (version 1.1.0, 18 Dec 2026, after the
  Ombudsman test set showed published decisions treating such cases as careless);
* careless misrepresentation: the remedy depends on what the insurer would have
  done had it known. If it would not have offered cover, avoid the policy and
  refund premiums. If it would have charged more, pay proportionately
  (sum assured times premium charged over premium that should have been charged).

Every claim that is not paid in full, and every claim above the auto-pay
limit, waits for a Claims manager.
"""

from __future__ import annotations

from datetime import date

from ..limits import LIMITS
from .base import Agent, AgentContext
from .pricing import annual_premium
from .underwriting import manual_rating

LETTER_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["letter"],
    "properties": {"letter": {"type": "string"}},
}
LETTER_SYSTEM = (
    "You write letters for the claims team of a UK life insurer (a simulation; everyone is fictional). "
    "Write a short, warm, plain-English letter to the family about the claim decision you are given. "
    "Do not change or add to the decision or amounts. Answer only with the JSON object requested."
)


class ClaimsAgent(Agent):
    name = "claims"
    version = "1.1.0"
    owner = "SMF24 Chief Operations"
    model_capable = True

    def run(self, case, ctx: AgentContext):
        pol = ctx.inputs["policy"]
        note = ctx.inputs["notification"]
        evidence = ctx.inputs.get("evidence", {})
        reasons: list[str] = []
        death = date.fromisoformat(note["date_of_death"])
        if not (date.fromisoformat(pol["start_date"]) <= death <= date.fromisoformat(pol["end_date"])):
            return self._decide(ctx, pol, "decline_not_covered", 0, ["DEATH_OUTSIDE_COVER_PERIOD"])
        if pol.get("status") != "in_force":
            return self._decide(ctx, pol, "decline_not_covered", 0, ["POLICY_NOT_IN_FORCE"])
        reasons.append("DEATH_WITHIN_TERM")

        declared = ctx.read_health(self.name, case, purpose="claim assessment: compare declaration with medical record")
        declared_codes = {c["code"] for c in declared["conditions"]}
        missing = [c for c in evidence.get("conditions_on_record", [])
                   if c["code"] not in declared_codes and c["years_before_application"] >= 0]
        sa = pol["sum_assured"]
        if not missing:
            reasons.append("DECLARATION_MATCHES_RECORD")
            return self._decide(ctx, pol, "pay_full", sa, reasons)

        reasons += [f"UNDISCLOSED_{c['code']}" for c in missing]
        if any(c.get("discussed_with_patient") for c in missing):
            reasons.append("GP_DISCUSSED_BEFORE_APPLYING")
        reasons.append("MISREPRESENTATION_CARELESS")
        true_summary = {**declared, "conditions": declared["conditions"] + [
            {"code": c["code"], "years_since_diagnosis": c["years_since_diagnosis_at_application"],
             "controlled": c["controlled"]} for c in missing]}
        outcome, multiplier, _ = manual_rating(true_summary, pol["occupation_class"])
        if outcome in ("decline", "postpone", "refer") or multiplier > LIMITS.max_rating_multiplier:
            reasons.append(f"WOULD_HAVE_{outcome.upper()}")
            return self._decide(ctx, pol, "avoid_refund_premiums", 0, reasons,
                                refund=pol["premiums_paid_gbp"])
        basis = pol.get("basis")  # the basis the policy was priced on
        charged = annual_premium(pol["age_next_birthday"], pol["term_years"], sa, pol["rating_multiplier"],
                                 pol["smoker"], basis)
        correct = annual_premium(pol["age_next_birthday"], pol["term_years"], sa, multiplier, pol["smoker"], basis)
        if correct <= charged * 1.0001:
            reasons.append("WOULD_HAVE_CHARGED_SAME")
            return self._decide(ctx, pol, "pay_full", sa, reasons)
        amount = round(sa * charged / correct, 2)
        reasons.append(f"PROPORTIONATE_{round(100 * charged / correct)}PCT")
        return self._decide(ctx, pol, "pay_proportionate", amount, reasons)

    def _decide(self, ctx, pol, decision, amount, reasons, refund=0.0):
        out = {"claim_id": f"CL-{pol['policy_id']}", "decision": decision, "amount_gbp": amount,
               "premium_refund_gbp": refund}
        facts = f"Decision: {decision}. Amount payable: £{amount:,.2f}. Premium refund: £{refund:,.2f}."
        letter, model, mreasons = self.ask_model(ctx, "claim_letter", LETTER_SYSTEM, facts, LETTER_SCHEMA)
        out["letter"] = (letter or {}).get("letter") or (
            "We're very sorry for your loss. " + {
                "pay_full": f"We will pay the full claim of £{amount:,.2f}.",
                "pay_proportionate": f"We will pay £{amount:,.2f}. A colleague will explain how we worked this out.",
            }.get(decision, "A colleague will contact you to explain our decision and your options, "
                            "including your right to refer it to the Financial Ombudsman."))
        gate = None
        if decision != "pay_full" or amount > LIMITS.claim_auto_pay_max:
            gate = "claim_decision"
        return self.result(out, list(reasons) + mreasons, needs_human=gate, model=model)
