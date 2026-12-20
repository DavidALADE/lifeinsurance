"""The general ledger and monthly accounts (build plan section 17).

Every pound the company receives, owes or pays is posted here as a balanced double-entry journal. A journal whose
debits and credits don't agree to the penny is refused. Each month the ledger produces a trial balance, a profit
and loss account, a balance sheet and a bridge from last month's own funds to this month's, and checks itself
against the records it summarises (the sub-ledgers):

    bank account              the simulated bank's balance
    investments               the cash and gilts the Investment agent holds
    premiums receivable       the arrears on every policy, and the arrears control account
    claims and refunds owed   the claims register: settled but not yet paid
    claims incurred           the claims register: settled this month
    suspense                  money received that nobody has claimed yet
    reinsurance               the treaty bordereau: 50% of premiums received and claims paid, 10% commission
    expenses                  the expense schedule
    technical provisions      the Actuarial agent's reserves and risk margin
    own funds                 the Actuarial agent's own funds

These checks join the month-end close (insurer/money.py): a difference stops the close and goes to the Chief
Finance Officer, like any other failed check.

Amounts are kept in whole pence, so totals never drift. Debits are positive, credits negative.

SIMPLIFIED, and stated: premiums are recognised when billed (each month's Direct Debit, or an instalment of a
support plan); unpaid premiums are carried as a receivable with a full allowance, because a life policy's
unpaid premiums can't be enforced (the Actuarial agent gives them no value either); the reinsurance treaty
settles on cash each month, so no reinsurance balance is carried; the reserves are the Actuarial agent's
(net of reinsurance), not an accounting standard's. Section 21 adds IFRS 17-style accounts.

For validation, posting errors can be planted (a journal posted to the wrong account, a missed accrual, a
reversal posted twice). The company never reads the hidden list; validation checks that each one stopped the close.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# code: (name, kind, statement line, plain definition). kind: asset, liability, equity, income, expense.
CHART: dict[str, tuple[str, str, str, str]] = {
    "1000": ("Bank: collections and payments account", "asset", "Cash",
             "The account Direct Debits are collected into and claims, suppliers and the reinsurer are paid from. "
             "It agrees with the bank statement."),
    "1010": ("Cash with the investment manager", "asset", "Cash",
             "Cash held with the investments. The Investment agent's cash figure is this plus the bank account. "
             "Either can show below nil: the simulation nets the transfers between them rather than making them."),
    "1100": ("Gilts: short (up to 5 years)", "asset", "Investments", "UK government bonds, valued at market."),
    "1110": ("Gilts: medium (5 to 15 years)", "asset", "Investments", "UK government bonds, valued at market."),
    "1120": ("Gilts: long (over 15 years)", "asset", "Investments", "UK government bonds, valued at market."),
    "1300": ("Premiums receivable", "asset", "Premiums receivable",
             "Premiums billed but not yet paid: the arrears on every policy."),
    "1310": ("Allowance for unpaid premiums", "asset", "Premiums receivable",
             "Takes unpaid premiums to nil: a life policy's unpaid premiums can't be enforced as a debt."),
    "1400": ("Reinsurance balances", "asset", "Reinsurance balances",
             "What the reinsurer owes, less what is owed to it. The treaty settles each month, so this is "
             "normally nil."),
    "2000": ("Technical provisions: best estimate", "liability", "Technical provisions",
             "Future claims less future premiums on the in-force policies, net of reinsurance (the Actuarial "
             "agent's reserves)."),
    "2010": ("Technical provisions: risk margin", "liability", "Technical provisions",
             "The extra a buyer of the policies would want for holding capital against them."),
    "2100": ("Claims payable", "liability", "Claims and refunds payable", "Claims agreed but not yet paid."),
    "2110": ("Premium refunds payable", "liability", "Claims and refunds payable",
             "Premiums to give back (cancellations, and premiums paid after a death) not yet paid."),
    "2200": ("Overpayments to refund", "liability", "Other payables",
             "Money a customer paid twice, until it is sent back."),
    "2300": ("Suspense: money not yet identified", "liability", "Other payables",
             "Money received that can't yet be matched to a policy. It belongs to someone else until matched or "
             "returned."),
    "2400": ("Suppliers", "liability", "Other payables", "Invoices received and not yet paid (section 18)."),
    "2500": ("Tax", "liability", "Other payables", "Tax owed (section 21)."),
    "3000": ("Share capital", "equity", "Share capital", "The money the owners put in to start the company."),
    "3100": ("Retained profit", "equity", "Retained profit", "Profits kept from earlier years."),
    "4000": ("Premiums written", "income", "Premiums", "Premiums billed to customers."),
    "4020": ("Premium refunds", "income", "Premiums", "Premiums given back (a reduction of income)."),
    "4030": ("Premiums not collected", "income", "Premiums",
             "Unpaid premiums taken off when a policy ends, or moved into a support plan to be billed again later."),
    "4100": ("Reinsurance premiums", "expense", "Reinsurance", "The reinsurer's share of premiums received."),
    "4120": ("Reinsurance: in-force transfer", "expense", "Reinsurance",
             "When the treaty changes, the reserves on the share of the in-force policies passed to (or taken back "
             "from) the reinsurer (section 19)."),
    "4110": ("Reinsurance commission", "income", "Reinsurance",
             "What the reinsurer pays towards the company's costs (10% of the premiums ceded)."),
    "4200": ("Investment income", "income", "Investment return", "Interest earned on cash and gilts."),
    "4290": ("Dealing differences", "income", "Investment return",
             "Pennies left over when trades are rounded to whole pounds."),
    "4300": ("Gains and losses on investments", "income", "Investment return",
             "The change in the market value of gilts when interest rates move."),
    "5000": ("Claims", "expense", "Claims", "Death claims agreed, before the reinsurer's share."),
    "5010": ("Reinsurance recoveries", "income", "Reinsurance", "The reinsurer's share of claims paid."),
    "5100": ("Change in best estimate", "expense", "Change in technical provisions",
             "The rise (or fall) in the reserves this month."),
    "5110": ("Change in risk margin", "expense", "Change in technical provisions",
             "The rise (or fall) in the risk margin this month."),
    "5200": ("Running costs", "expense", "Expenses", "The fixed monthly cost of running the company."),
    "5210": ("Policy administration", "expense", "Expenses", "The cost per policy per month."),
    "5220": ("Acquisition costs", "expense", "Expenses", "The cost of selling and setting up each new policy."),
    "5300": ("Bank charges", "expense", "Expenses", "Charges taken by the bank."),
    "5400": ("Unpaid premiums allowance: change", "expense", "Premiums",
             "The rise (or fall) in the allowance for unpaid premiums."),
}
GILTS = {"cash": "1010", "gilts_short": "1100", "gilts_medium": "1110", "gilts_long": "1120"}

# How the P&L lines feed the own-funds bridge, in the order shown.
BRIDGE = ("Premiums", "Reinsurance", "Claims", "Expenses", "Change in technical provisions", "Investment return")
BS_ORDER = ("Cash", "Investments", "Premiums receivable", "Reinsurance balances", "Technical provisions",
            "Claims and refunds payable", "Other payables", "Share capital", "Retained profit")

PLANT_KINDS = ("wrong_account", "missed_accrual", "reversal_twice")
# which journal each planted error spoils, and the ledger check it should trip
PLANT_TARGET = {"wrong_account": ("expenses", "invoice_approved"), "missed_accrual": ("reserve_movement", "risk_margin_movement"),
                "reversal_twice": ("dd_unpaid",)}


class UnbalancedJournal(ValueError):
    pass


def p(gbp: float) -> int:
    """Pounds to whole pence."""
    return int(round(gbp * 100))


def gbp(pence: int) -> float:
    return round(pence / 100, 2)


@dataclass
class Books:
    balances: dict[str, int] = field(default_factory=lambda: {c: 0 for c in CHART})
    journals: list[dict[str, Any]] = field(default_factory=list)
    month_moves: dict[str, int] = field(default_factory=dict)  # movements since the last monthly accounts
    corrections: dict[str, int] = field(default_factory=dict)  # of which corrections of an earlier month
    months: list[dict[str, Any]] = field(default_factory=list)
    plant: dict[str, str] = field(default_factory=dict)  # validation only: month (YYYY-MM) -> kind
    truth: list[dict[str, Any]] = field(default_factory=list)  # validation only: what was planted, never read by the company
    month: str = ""  # the month being posted (YYYY-MM)
    _mark: int = 0  # journals in earlier monthly accounts

    # ---- posting ---------------------------------------------------------------------------------------------
    def post(self, date: str, memo: str, lines: list[tuple[str, float]], source: str, actor: str = "finance",
             kind: str = "", ref: str = "") -> dict[str, Any] | None:
        """Post a journal: lines are (account code, pounds), debits positive and credits negative. Refused unless
        it balances to the penny. A journal with nothing in it is skipped."""
        pence: dict[str, int] = {}
        for code, amt in lines:
            if code not in CHART:
                raise UnbalancedJournal(f"no account {code} in the chart of accounts")
            pence[code] = pence.get(code, 0) + p(amt)
        pence = {c: v for c, v in pence.items() if v}
        if sum(pence.values()) != 0:
            raise UnbalancedJournal(f"{memo}: debits and credits differ by £{gbp(sum(pence.values())):,.2f}")
        if not pence:
            return None
        planted = self.plant.get(self.month) if kind and kind in PLANT_TARGET.get(self.plant.get(self.month, ""), ()) \
            and not any(t["month"] == self.month for t in self.truth) else None
        if planted == "wrong_account" and "5200" not in pence:  # only a journal with running costs in it
            planted = None
        if planted:
            return self._planted(planted, date, memo, pence, source, actor, kind, ref)
        return self._write(date, memo, pence, source, actor, kind, ref)

    def _write(self, date, memo, pence, source, actor, kind, ref, **extra) -> dict[str, Any]:
        j = {"id": f"J{len(self.journals) + 1:06d}", "date": date, "memo": memo, "source": source, "actor": actor,
             "kind": kind, "ref": ref, "lines": [{"account": c, "pence": v} for c, v in sorted(pence.items())], **extra}
        self.journals.append(j)
        for c, v in pence.items():
            self.balances[c] += v
            if kind != "year_end":
                self.month_moves[c] = self.month_moves.get(c, 0) + v
            if kind == "correction":
                self.corrections[c] = self.corrections.get(c, 0) + v
        return j

    def _planted(self, k, date, memo, pence, source, actor, kind, ref) -> dict[str, Any]:
        """Validation only: post the journal wrongly, and remember (hidden) how to put it right."""
        if k == "wrong_account":  # running costs posted to claims payable instead of running costs
            wrong = dict(pence)
            moved = wrong.pop("5200", 0)
            wrong["2100"] = wrong.get("2100", 0) + moved
            j = self._write(date, memo, wrong, source, actor, kind, ref)
            fix = {"2100": -moved, "5200": moved}
        elif k == "missed_accrual":  # the month's reserve movement never posted
            j, fix = None, dict(pence)
        else:  # reversal_twice: the unpaid Direct Debits returned, posted twice
            j = self._write(date, memo, pence, source, actor, kind, ref)
            self._write(date, memo, pence, source, actor, kind, ref)
            fix = {c: -v for c, v in pence.items()}
        self.truth.append({"month": self.month, "kind": k, "journal": kind, "fix": fix, "corrected": None})
        return j

    def correct_planted(self, month: str, date: str, signed_by: str) -> bool:
        """When the Chief Finance Officer signs a failed close, the difference found is corrected (the hidden list
        holds the correcting entry, standing in for the person's investigation)."""
        done = False
        for t in self.truth:
            if t["month"] == month and t["corrected"] is None:
                self._write(date, f"Correction signed by {signed_by}: {t['kind'].replace('_', ' ')} in {month}",
                            t["fix"], "month_end_close", "Chief Finance Officer", "correction", f"M{month}")
                t["corrected"] = date
                done = True
        return done

    # ---- asset movements the Investment agent makes ------------------------------------------------------------
    def assets_moved(self, before: dict[str, float], after: dict[str, float], date: str, memo: str, contra: str,
                     source: str, actor: str = "investment", kind: str = "") -> None:
        lines = [(GILTS[k], (p(after[k]) - p(before.get(k, 0.0))) / 100) for k in after]
        total = sum(p(a) for _, a in lines)
        self.post(date, memo, lines + [(contra, -total / 100)], source, actor, kind)

    # ---- reading -----------------------------------------------------------------------------------------------
    def balance(self, *codes: str) -> float:
        return gbp(sum(self.balances[c] for c in codes))

    def of_kind(self, kind: str) -> list[str]:
        return [c for c, v in CHART.items() if v[1] == kind]

    def other_liabilities(self) -> float:
        """What the company owes besides its policies (claims and refunds agreed but unpaid, overpayments,
        suspense, suppliers, tax): the Actuarial agent takes these off its own funds."""
        # Section 19: money the reinsurer owes (account 1400) counts for the company, as a negative amount owed.
        return gbp(-sum(self.balances[c] for c in ("2100", "2110", "2200", "2300", "2400", "2500"))
                   - self.balances["1400"])

    def own_funds(self) -> float:
        return gbp(sum(self.balances[c] for c in self.of_kind("asset"))
                   + sum(self.balances[c] for c in self.of_kind("liability")))

    def trial_balance(self) -> list[dict[str, Any]]:
        return [{"account": c, "name": CHART[c][0], "debit": gbp(v) if v > 0 else 0.0,
                 "credit": gbp(-v) if v < 0 else 0.0} for c, v in self.balances.items() if v]

    def pnl(self) -> dict[str, float]:
        """This month's profit and loss by line (positive = adds to profit)."""
        lines = {k: 0 for k in BRIDGE}
        for c, v in self.month_moves.items():
            if CHART[c][1] in ("income", "expense"):
                lines[CHART[c][2]] -= v
        return {k: gbp(v) for k, v in lines.items()}

    def balance_sheet(self) -> dict[str, float]:
        lines = {k: 0 for k in BS_ORDER}
        for c, v in self.balances.items():
            kind = CHART[c][1]
            if kind in ("asset",):
                lines[CHART[c][2]] += v
            elif kind in ("liability", "equity"):
                lines[CHART[c][2]] -= v
            else:  # this year's profit so far, until the year-end closes it to retained profit
                lines["Retained profit"] -= v
        return {k: gbp(v) for k, v in lines.items()}

    # ---- month-end -----------------------------------------------------------------------------------------------
    def month_end(self, company, act: dict[str, Any], fin: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
        """After the month's payments, investment and valuation: post the reserve movement and the unpaid premiums
        allowance, then produce the accounts and compare the ledger with every sub-ledger. Returns the close facts."""
        from .money import month_end
        end = month_end(company.today)
        for code, exp, key, label, kind in (("2000", "5100", "reserves_net_gbp", "best estimate", "reserve_movement"),
                                             ("2010", "5110", "risk_margin_gbp", "risk margin", "risk_margin_movement")):
            move = round(act[key] + self.balance(code), 2)  # the liability's credit balance up to the valuation
            self.post(end, f"Change in technical provisions: {label} (Actuarial valuation)",
                      [(exp, move), (code, -move)], "actuarial.valuation", "actuarial", kind, company.month_id)
        move = -(self.balance("1300") + self.balance("1310"))
        self.post(end, "Allowance for unpaid premiums brought to the premiums receivable",
                  [("5400", -move), ("1310", move)], "month_end", "finance", "allowance", company.month_id)
        mt = company.money
        pending = company._pending_payments
        undecided = round(sum(s["amount"] for s in mt.suspense if s["decision"] is None), 2)
        assets = company.assets
        settled = expected["claims_settled_gbp"]

        def this_month(*codes):  # the month's own postings, leaving out corrections of an earlier month
            return gbp(sum(self.month_moves.get(c, 0) - self.corrections.get(c, 0) for c in codes))

        ledger = {
            "trial_balance": [gbp(sum(v for v in self.balances.values() if v > 0)),
                              gbp(-sum(v for v in self.balances.values() if v < 0))],
            "bank": [self.balance("1000"), mt.bank.balance],
            "investments": [self.balance("1000", "1010", "1100", "1110", "1120"),
                            gbp(sum(p(v) for v in assets.values()))],
            "premiums_receivable": [self.balance("1300"),
                                    round(sum(q["arrears_gbp"] for q in company.policies.values()), 2)],
            "arrears_control": [self.balance("1300"), mt.arrears_control],
            "claims_payable": [-self.balance("2100", "2110"), round(sum(a + r for a, r in pending), 2)],
            "claims_incurred": [this_month("5000"), settled],
            "suspense": [-self.balance("2300"), undecided],
            "reinsurance": [this_month("4100", "4110", "5010"),
                            round(fin["ceded_gbp"] - fin["journal"]["reinsurance_commission"]
                                  - fin["journal"]["reinsurance_recoveries"], 2)],
            "expenses": [this_month("5200", "5210", "5220"),
                         company.payables.approved_this_month if company.payables is not None else -fin["journal"]["expenses"]],
            **({"suppliers": [-self.balance("2400"), company.payables.outstanding()]} if company.payables is not None else {}),
            "technical_provisions": [-self.balance("2000", "2010"),
                                     round(act["reserves_net_gbp"] + act["risk_margin_gbp"], 2)],
            "own_funds": [self.own_funds(), act["own_funds_gbp"]],
        }
        return ledger

    def accounts(self, company, ledger: dict[str, Any]) -> dict[str, Any]:
        """The month's accounts, kept for the Finance desk. Called once the close has run."""
        prev = self.months[-1]["own_funds_gbp"] if self.months else 0.0
        pnl = self.pnl()
        capital = gbp(-sum(v for c, v in self.month_moves.items() if CHART[c][1] == "equity"))
        of = self.own_funds()
        bridge = [{"line": "Own funds at the start of the month", "gbp": prev}]
        if capital:
            bridge.append({"line": "Capital paid in", "gbp": capital})
        bridge += [{"line": k, "gbp": v} for k, v in pnl.items()]
        bridge.append({"line": "Own funds at the end of the month", "gbp": of})
        new = self.journals[self._mark:]
        m = {"month": company.month_id, "trial_balance": self.trial_balance(),
             "trial_balance_totals": ledger["trial_balance"], "pnl": pnl, "profit_gbp": round(sum(pnl.values()), 2),
             "balance_sheet": self.balance_sheet(), "own_funds_gbp": of, "bridge": bridge,
             "bridge_agrees": abs(prev + capital + sum(pnl.values()) - of) < 0.005,
             "checks": {k: {"ledger": v[0], "record": v[1], "agrees": abs(v[0] - v[1]) < 0.005}
                        for k, v in ledger.items()},
             "journals": len(new), "journal_range": [new[0]["id"], new[-1]["id"]] if new else None,
             "planted": [t["kind"] for t in self.truth if t["month"] == company.today[:7]]}
        self.months.append(m)
        pay = company.payables
        if pay is not None:  # section 18: the month's approvals start again
            if pay.months:
                pay.months[-1].update(approved_gbp=pay.approved_this_month, owed_at_month_end_gbp=pay.outstanding())
            pay.approved_this_month = 0.0
        self._mark = len(self.journals)
        self.month_moves, self.corrections = {}, {}
        if company.today[5:7] == "12":
            self._year_end(company)
        return m

    def _year_end(self, company) -> None:
        """Close the year's income and expense accounts to retained profit."""
        from .money import month_end
        lines, profit = [], 0
        for c, v in self.balances.items():
            if v and CHART[c][1] in ("income", "expense"):
                lines.append((c, -v / 100))
                profit += v
        if lines:
            self.post(month_end(company.today), f"Year-end: {company.today[:4]} profit to retained profit",
                      lines + [("3100", profit / 100)], "year_end", "finance", "year_end", company.today[:4])

    def chart(self) -> list[dict[str, str]]:
        return [{"account": c, "name": n, "kind": k, "line": ln, "definition": d} for c, (n, k, ln, d) in CHART.items()]


def score_planted(books: Books, closes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Validation: did every planted posting error stop the month's close? (compares with the hidden list)"""
    rows = []
    for t in books.truth:
        c = closes.get(f"M{t['month']}", {})
        failed = [f for f in c.get("failed", []) if f.startswith("ledger_")]
        rows.append({"month": t["month"], "kind": t["kind"], "stopped_close": bool(failed), "checks_failed": failed,
                     "corrected": t["corrected"]})
    return {"planted": len(rows), "stopped": sum(r["stopped_close"] for r in rows), "rows": rows}
