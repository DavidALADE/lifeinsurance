"""Payables Agent (build plan section 18): checks every supplier invoice before the company owes it.

Published rules, no model:

* The supplier must have a contract on file. An invoice from anyone else goes to a Finance manager, with a
  recommendation not to pay it.
* An invoice already received (the same number, or the same work for the same period at the same amount) is
  rejected as a duplicate.
* The amount must match the contract: its rate times the quantity, to within 1% or £1. More than that goes to a Finance
  manager with a recommendation to dispute it.
* Spending in the category this year, with this invoice, must stay within 105% of the budget so far. Beyond that a
  Finance manager decides.
* Approval limits: within the contract and the budget the agent approves up to £5,000; above £5,000 a Finance
  manager signs; above £25,000 the Chief Finance Officer.
* A request to change a supplier's bank details is never acted on by the agent. A Finance manager calls the supplier
  back on the number already on file (never one given in the request) before anything changes.

The agent only approves invoices. Paying them is the Finance agent's payment run, so no one both approves and pays.
"""

from __future__ import annotations

from .base import Agent, AgentContext

AGENT_LIMIT_GBP = 5_000.0
MANAGER_LIMIT_GBP = 25_000.0
TOLERANCE = 0.01
BUDGET_HEADROOM = 1.05


class PayablesAgent(Agent):
    name = "payables"
    version = "1.0.0"
    owner = "SMF2 Chief Finance Officer"

    def run(self, case, ctx: AgentContext):
        if ctx.inputs.get("task") == "bank_change":
            return self._bank_change(ctx.inputs)
        return self._check(ctx.inputs)

    def _check(self, inp):
        inv, contract, seen, budget = inp["invoice"], inp.get("contract"), inp.get("seen", []), inp.get("budget") or {}
        amount = inv["amount"]
        out = {"number": inv["number"], "supplier_id": inv.get("supplier_id"), "amount": amount}
        if contract is None:
            return self.result({**out, "decision": "refer", "recommend": "reject", "expected_gbp": None,
                                "why": "No contract with this supplier: nothing was ordered."},
                               ["UNCONTRACTED_SUPPLIER"], needs_human="invoice_exception")
        for s in seen:
            if s["status"] in ("rejected", "disputed"):
                continue
            if s["number"] == inv["number"] or (s["period"] == inv["period"] and abs(s["amount"] - amount) < 0.005
                                                 and s.get("quantity") == inv.get("quantity") and not inv.get("corrects")):
                return self.result({**out, "decision": "reject", "recommend": "reject", "duplicate_of": s["number"],
                                    "why": f"Already received as {s['number']}."}, ["DUPLICATE_INVOICE"])
        expected = round(contract["rate"] * inv["quantity"], 2)
        out["expected_gbp"] = expected
        if amount > expected + max(1.0, expected * TOLERANCE):
            return self.result({**out, "decision": "refer", "recommend": "reject",
                                "why": f"£{amount:,.2f} invoiced; the contract allows £{expected:,.2f}. Dispute it."},
                               ["OVER_CONTRACT"], needs_human="invoice_exception")
        reasons = ["CONTRACT_MATCHED"]
        if budget and budget.get("ytd_approved_gbp", 0) + amount > budget.get("ytd_budget_gbp", 0) * BUDGET_HEADROOM:
            return self.result({**out, "decision": "refer", "recommend": "approve",
                                "why": "Within the contract but over the category's budget so far this year."},
                               reasons + ["OVER_BUDGET"], needs_human="invoice_exception")
        reasons.append("WITHIN_BUDGET")
        if amount > MANAGER_LIMIT_GBP:
            return self.result({**out, "decision": "refer", "recommend": "approve", "why": "Over £25,000: the CFO signs."},
                               reasons + ["OVER_25K"], needs_human="invoice_over_25k")
        if amount > AGENT_LIMIT_GBP:
            return self.result({**out, "decision": "refer", "recommend": "approve", "why": "Over £5,000: a Finance manager signs."},
                               reasons + ["OVER_5K"], needs_human="invoice_over_5k")
        return self.result({**out, "decision": "approve", "recommend": "approve", "why": "Matches the contract, within budget and the agent's limit."},
                           reasons + ["APPROVED_WITHIN_LIMIT"])

    def _bank_change(self, inp):
        req, contract = inp["request"], inp.get("contract")
        out = {"request_id": req["request_id"], "supplier_id": req["supplier_id"], "decision": "refer",
               "instruction": "Call the supplier back on the number on file before changing anything. Never use "
                              "contact details given in the request.",
               "phone_on_file": (contract or {}).get("phone_on_file")}
        return self.result(out, ["BANK_DETAILS_CHANGE_REQUESTED", "CALL_BACK_REQUIRED"], needs_human="supplier_bank_change")
