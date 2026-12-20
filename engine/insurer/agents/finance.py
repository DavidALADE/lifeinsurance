"""Finance and Reinsurance Agent: monthly bookkeeping in fake money.

Collects premiums, records missed payments, pays expenses, settles claims and
the reinsurance treaty, and produces management accounts. The treaty and
expense figures are ILLUSTRATIVE assumptions, not quotes from a reinsurer.

Since build plan section 13 it also reconciles the bank account to the cash book
(task "reconcile") and closes the books each month (task "close"), both by
published rules. A close that doesn't pass every check goes to the Chief Finance
Officer; it never closes itself with a difference left unexplained. Since section 17 the
close also compares the general ledger (insurer/books.py) with every record it summarises.
"""

from __future__ import annotations

from .base import Agent, AgentContext
from . import capital_rules

from ..reinsurance import DEFAULT_TREATY

TREATY = {"id": DEFAULT_TREATY["id"], "type": "quota_share", "ceded_share": DEFAULT_TREATY["quota_share"],
          "reinsurance_commission": DEFAULT_TREATY["reinsurance_commission"]}  # the starting treaty (kept for old callers)
EXPENSES = {"per_policy_month_gbp": 4.0, "acquisition_per_policy_gbp": 150.0, "fixed_month_gbp": 20_000.0}
LAPSE_AFTER_MISSED = 2  # consecutive missed Direct Debits
# Section 17: each check compares a general ledger figure with the record it summarises.
LEDGER_CHECKS = {
    "trial_balance": ("Trial balance balances", "credits"),
    "bank": ("Bank account agrees with the bank", "bank statement"),
    "investments": ("Cash and investments agree with the investment records", "investment records"),
    "premiums_receivable": ("Premiums receivable agree with the arrears on policies", "arrears on policies"),
    "arrears_control": ("Premiums receivable agree with the arrears control account", "arrears control account"),
    "claims_payable": ("Claims and refunds payable agree with the claims register", "claims register"),
    "claims_incurred": ("Claims this month agree with the claims register", "claims register"),
    "suspense": ("Suspense agrees with the suspense list", "suspense list"),
    "reinsurance": ("Reinsurance agrees with the bordereau", "bordereau"),
    "expenses": ("Expenses agree with the expense schedule", "expense schedule"),
    "suppliers": ("Money owed to suppliers agrees with the approved, unpaid invoices", "invoice register"),
    "technical_provisions": ("Technical provisions agree with the actuarial valuation", "actuarial valuation"),
    "own_funds": ("Own funds agree with the Actuarial agent's", "Actuarial agent"),
}


class FinanceAgent(Agent):
    name = "finance"
    version = "1.5.0"
    owner = "SMF2 Chief Finance Officer"

    def run(self, case, ctx: AgentContext):
        task = ctx.inputs.get("task", "journal")
        if task == "reconcile":
            return self._reconcile(ctx.inputs)
        if task == "close":
            return self._close(ctx.inputs)
        if task == "payment_run":
            return self._payment_run(ctx.inputs)
        if task == "capital":
            out, reasons, gate = capital_rules.capital(ctx.inputs)
            return self.result(out, reasons, needs_human=gate)
        if task == "reinsurance_review":
            out, reasons = capital_rules.reinsurance_review(ctx.inputs)
            return self.result(out, reasons, needs_human="reinsurance_choice")
        return self._journal(ctx)

    def _journal(self, ctx: AgentContext):
        inp = ctx.inputs
        collections = inp["collections"]  # [{policy_id, premium_gbp, amount_gbp?, paid, missed_before}]
        cured = set(inp.get("arrears_cleared", []))  # paid what they owed by bank transfer this month (section 13)
        money = inp.get("money", {})  # section 13: other money through the bank this month
        # paid is True (collected), False (unpaid) or None (a payment holiday: nothing was due, section 14).
        premiums = (sum(c.get("amount_gbp", c["premium_gbp"]) for c in collections if c["paid"] is True)
                    + money.get("arrears_received_gbp", 0.0) + money.get("reinstatement_received_gbp", 0.0)
                    - money.get("premium_reversals_gbp", 0.0))
        missed = [c["policy_id"] for c in collections if c["paid"] is False and c["policy_id"] not in cured]
        if "lapses" in inp:  # section 14: credit control decides lapses after letters, support and a second check
            lapses = list(inp["lapses"])
        else:  # the old rule, kept only for the books of a run with no credit control (not ICOBS 2.7 compliant)
            lapses = [c["policy_id"] for c in collections if c["paid"] is False and c["policy_id"] not in cured
                      and c["missed_before"] + 1 >= LAPSE_AFTER_MISSED]
        claims_paid = sum(inp.get("claims_paid_gbp", []))
        refunds = sum(inp.get("premium_refunds_gbp", []))
        treaty = inp.get("treaty") or DEFAULT_TREATY
        shares = inp.get("ceded_shares")  # section 19: {policy_id: the reinsurer's share}, by the treaty in force
        if shares is None:
            ceded = premiums * treaty["quota_share"]
            recoveries = claims_paid * treaty["quota_share"]
        else:
            paid_in = [(c.get("amount_gbp", c["premium_gbp"]), shares.get(c["policy_id"], treaty["quota_share"]))
                       for c in collections if c["paid"] is True]
            by_dd = sum(a for a, _ in paid_in)
            avg = sum(a * s for a, s in paid_in) / by_dd if by_dd else treaty["quota_share"]
            ceded = sum(a * s for a, s in paid_in) + (premiums - by_dd) * avg  # other premium money at the average
            claim_shares = inp.get("claims_paid_shares") or [treaty["quota_share"]] * len(inp.get("claims_paid_gbp", []))
            recoveries = sum(a * s for a, s in zip(inp.get("claims_paid_gbp", []), claim_shares))
        commission = ceded * treaty["reinsurance_commission"]
        if "supplier_payments_gbp" in inp:  # section 18: what the weekly payment runs paid suppliers this month
            expenses = inp["supplier_payments_gbp"]
        else:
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
        if money:
            journal.update({
                "bank_charges": round(-money.get("bank_charges_gbp", 0.0), 2),
                "overpayments_received": round(money.get("overpayments_gbp", 0.0), 2),
                "overpayments_refunded": round(-money.get("overpayments_gbp", 0.0), 2),
                "suspense_received": round(money.get("suspense_received_gbp", 0.0), 2),
                "suspense_refunded": round(-money.get("suspense_refunded_gbp", 0.0), 2),
            })
        net_cash_flow = round(sum(journal.values()), 2)
        out = {"month": inp["month"], "journal": journal, "net_cash_flow_gbp": net_cash_flow,
               "suppliers_paid_by_run": "supplier_payments_gbp" in inp,
               "expenses_by_kind": {"running": EXPENSES["fixed_month_gbp"],
                                    "administration": EXPENSES["per_policy_month_gbp"] * len(collections),
                                    "acquisition": EXPENSES["acquisition_per_policy_gbp"] * inp.get("new_policies", 0)},
               "missed_payments": missed, "lapses": lapses, "treaty": treaty["id"],
               "ceded_gbp": round(ceded, 2), "premiums_basis_gbp": round(premiums, 2)}
        on_holiday = sum(c["paid"] is None for c in collections)
        reasons = [f"COLLECTED_{len(collections) - len(missed) - on_holiday}_OF_{len(collections) - on_holiday}",
                   f"LAPSED_{len(lapses)}", "BORDEREAU_PREPARED"] + ([f"PAYMENT_HOLIDAY_{on_holiday}"] if on_holiday else [])
        return self.result(out, reasons)

    # ---- the weekly supplier payment run (section 18) ---------------------------------------------------------------
    def _payment_run(self, inp):
        """Pay each approved invoice that falls due by the next run, only to the bank details on the contract file.
        Segregation of duties: the Finance agent releases payments; it never approved the invoice it pays."""
        paid, held = [], []
        for ln in inp["lines"]:
            why = None
            if ln["status"] != "approved":
                why = "not approved"
            elif ln.get("paid_on"):
                why = "already paid"
            elif ln["approved_by"] == self.name:
                why = "approved by the agent releasing the payment"
            elif not ln.get("pay_to") or ln["pay_to"] != ln["details_on_file"]:
                why = "not the bank details on the contract file"
            (held if why else paid).append({**ln, **({"why": why} if why else {})})
        total = round(sum(ln["amount"] for ln in paid), 2)
        out = {"run_date": inp["run_date"], "paid": [{"number": ln["number"], "supplier_id": ln["supplier_id"],
                                                    "amount": ln["amount"], "pay_to": ln["pay_to"]} for ln in paid],
               "held": [{"number": ln["number"], "why": ln["why"]} for ln in held], "total_gbp": total}
        reasons = [f"PAID_{len(paid)}_INVOICES"] + ([f"HELD_{len(held)}"] if held else []) + ["PAID_TO_DETAILS_ON_FILE"]
        return self.result(out, reasons)

    # ---- bank reconciliation (section 13) ------------------------------------------------------------------------
    # What each kind of unexplained bank line means, and what the books need. Anything not listed is unexplained.
    EXPLAIN = {"direct_credit": "allocate", "dd_indemnity": "reverse_premium", "bank_charge": "post_expense"}

    @staticmethod
    def _key(e):
        return (e["type"], e["reference"], round(e["amount"], 2))

    def _reconcile(self, inp):
        """Match the month's bank statement lines with the cash book, one for one by type, reference and amount."""
        book = {}
        for e in inp["cash_book"]:
            if e.get("reversed"):  # an entry and its correction cancel out (a CFO-signed correction)
                continue
            book.setdefault(self._key(e), []).append(e)
        matched, to_explain, unexplained = 0, [], []
        for ln in inp["statement"]:
            hits = book.get(self._key(ln))
            if hits:
                hits.pop()
                matched += 1
            elif ln["type"] in self.EXPLAIN:
                to_explain.append({**ln, "action": self.EXPLAIN[ln["type"]]})
            else:
                unexplained.append({**ln, "side": "bank", "why": "on the bank statement but not in the cash book"})
        for es in book.values():
            unexplained += [{**e, "side": "books", "why": "in the cash book but not on the bank statement"} for e in es]
        out = {"month": inp["month"], "lines": len(inp["statement"]), "matched": matched, "to_explain": to_explain,
               "unexplained": unexplained}
        reasons = [f"MATCHED_{matched}_OF_{len(inp['statement'])}"] + \
            [f"EXPLAINED_{a.upper()}" for a in sorted({t["action"] for t in to_explain})] + \
            ([f"UNEXPLAINED_{len(unexplained)}"] if unexplained else ["NOTHING_UNEXPLAINED"])
        return self.result(out, reasons)

    # ---- month-end close (section 13) ----------------------------------------------------------------------------
    def _close(self, inp):
        f = inp["facts"]
        checks = [
            ("collections_posted", f["results_posted"] == f["items_sent"],
             f"{f['results_posted']} of {f['items_sent']} collection results posted"),
            ("bank_reconciled", f["unexplained"] == 0 and abs(f["bank_balance"] - f["book_balance"]) < 0.005,
             f"bank £{f['bank_balance']:,.2f}, books £{f['book_balance']:,.2f}, {f['unexplained']} unexplained"),
            ("arrears_agree", abs(f["arrears_policies_gbp"] - f["arrears_control_gbp"]) < 0.005,
             f"policies £{f['arrears_policies_gbp']:,.2f}, control account £{f['arrears_control_gbp']:,.2f}"),
            ("suspense_reviewed", f["suspense_over_30_days_undecided"] == 0,
             f"{f['suspense_items']} item(s) in suspense, {f['suspense_over_30_days_undecided']} over 30 days without a decision"),
            ("reinsurance_on_cash", abs(f["ceded_gbp"] - f["ceded_expected_gbp"]) < 0.005,
             f"ceded £{f['ceded_gbp']:,.2f} on premiums received"),
            ("journal_balances", abs(f["journal_total_gbp"] - f["cash_movement_gbp"]) < 0.005,
             f"journal £{f['journal_total_gbp']:,.2f}, cash movement £{f['cash_movement_gbp']:,.2f}"),
        ]
        for name, pair in f.get("ledger", {}).items():  # section 17: the general ledger against each record
            label, record = LEDGER_CHECKS[name]
            checks.append((f"ledger_{name}", abs(pair[0] - pair[1]) < 0.005,
                           f"ledger £{pair[0]:,.2f}, {record} £{pair[1]:,.2f}"))
        checklist = [{"check": c, "passed": bool(ok), "detail": d} for c, ok, d in checks]
        failed = [c["check"] for c in checklist if not c["passed"]]
        out = {"month": inp["month"], "status": "closed" if not failed else "needs_sign_off", "checklist": checklist,
               "failed": failed}
        reasons = ["CLOSE_ALL_CHECKS_PASSED"] if not failed else [f"CLOSE_FAILED_{c.upper()}" for c in failed]
        return self.result(out, reasons, needs_human="month_end_close" if failed else None)
