"""Finance and Reinsurance Agent: monthly bookkeeping in fake money.

Collects premiums, records missed payments, pays expenses, settles claims and
the reinsurance treaty, and produces management accounts. The treaty and
expense figures are ILLUSTRATIVE assumptions, not quotes from a reinsurer.
"""

from __future__ import annotations

from .base import Agent, AgentContext

TREATY = {"id": "ILLUSTRATIVE-QS-50", "type": "quota_share", "ceded_share": 0.50,
          "reinsurance_commission": 0.10}
EXPENSES = {"per_policy_month_gbp": 4.0, "acquisition_per_policy_gbp": 150.0, "fixed_month_gbp": 20_000.0}
LAPSE_AFTER_MISSED = 2  # consecutive missed Direct Debits


class FinanceAgent(Agent):
    name = "finance"
    version = "1.0.0"
    owner = "SMF2 Chief Finance Officer"

    def run(self, case, ctx: AgentContext):
        inp = ctx.inputs
        collections = inp["collections"]  # [{policy_id, premium_gbp, paid, missed_before}]
        premiums = sum(c["premium_gbp"] for c in collections if c["paid"])
        missed = [c["policy_id"] for c in collections if not c["paid"]]
        lapses = [c["policy_id"] for c in collections
                  if not c["paid"] and c["missed_before"] + 1 >= LAPSE_AFTER_MISSED]
        claims_paid = sum(inp.get("claims_paid_gbp", []))
        refunds = sum(inp.get("premium_refunds_gbp", []))
        share = TREATY["ceded_share"]
        ceded = premiums * share
        commission = ceded * TREATY["reinsurance_commission"]
        recoveries = claims_paid * share
        expenses = (EXPENSES["fixed_month_gbp"] + EXPENSES["per_policy_month_gbp"] * len(collections)
                    + EXPENSES["acquisition_per_policy_gbp"] * inp.get("new_policies", 0))
        journal = {
            "premiums_received": round(premiums, 2),
            "reinsurance_premium_ceded": round(-ceded, 2),
            "reinsurance_commission": round(commission, 2),
            "claims_paid": round(-claims_paid, 2),
            "reinsurance_recoveries": round(recoveries, 2),
            "premium_refunds": round(-refunds, 2),
            "expenses": round(-expenses, 2),
        }
        net_cash_flow = round(sum(journal.values()), 2)
        out = {"month": inp["month"], "journal": journal, "net_cash_flow_gbp": net_cash_flow,
               "missed_payments": missed, "lapses": lapses, "treaty": TREATY["id"]}
        reasons = [f"COLLECTED_{len(collections) - len(missed)}_OF_{len(collections)}",
                   f"LAPSED_{len(lapses)}", "BORDEREAU_PREPARED"]
        return self.result(out, reasons)
