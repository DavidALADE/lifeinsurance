"""The money trail (build plan section 13): collections, matching, bank reconciliation and the month-end close.

Each simulated month, in this order:

1. Collection run. The Collections Agent builds the Direct Debit file. The company records what it expects in its
   cash book, the simulated bank collects, and the bank's unpaid report (with Bacs reason codes) is posted: each
   unpaid premium becomes arrears on the policy and in the arrears control account.
2. Other money. The bank also shows money the company didn't arrange: transfers from customers (some without a
   reference), Direct Debit Guarantee claims and bank charges.
3. Reconciliation. Finance matches every bank line with the cash book. Lines it can explain get their entries:
   transfers are matched to policies by the Collections Agent (or go to suspense), Guarantee claims reverse the
   premium into arrears, charges are posted as expenses.
4. Credit control (section 14, insurer/credit.py) works the month's arrears cases. Then the month's journal
   (Finance), with the lapses credit control decided; arrears on a lapsed policy are written off,
   because a life policy has no debt the company can pursue. The company's own payments (claims, refunds,
   reinsurance, expenses) go to the bank and the cash book.
5. Final reconciliation and the month-end close checklist. If every check passes, the books close. If not, the
   Chief Finance Officer signs before they do. Money in suspense for over 30 days goes to a Finance manager.

The company never reads the bank's hidden list of planted problems; validation compares it with what was found.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from .queue import CLOSE_WORKING_DAYS, working_days_after
from .sim.bank import SimulatedBank, reference

SUSPENSE_DECISION_DAYS = 30


def month_end(today: str) -> str:
    d = date.fromisoformat(today)
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return (nxt - timedelta(days=1)).isoformat()


def collection_date(today: str) -> str:
    """The first working day on or after the 1st (the collection day for every policy in the simulation)."""
    d = date.fromisoformat(today[:8] + "01")
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


@dataclass
class MoneyTrail:
    bank: SimulatedBank
    cash_book: list[dict[str, Any]] = field(default_factory=list)
    suspense: list[dict[str, Any]] = field(default_factory=list)
    arrears_control: float = 0.0
    months: list[dict[str, Any]] = field(default_factory=list)  # one summary per month: the Collections desk
    closes: dict[str, dict[str, Any]] = field(default_factory=dict)
    plant_book_error: set[str] = field(default_factory=set)  # months to plant a cash book error in (validation)
    _bank_mark: int = 0
    _book_mark: int = 0
    _bank_open: float = 0.0
    _suspense_refunded: float = 0.0

    @property
    def book_balance(self) -> float:
        return round(sum(e["amount"] for e in self.cash_book), 2)

    def book(self, d: str, kind: str, amount: float, ref: str, **extra) -> None:
        if amount:
            self.cash_book.append({"date": d, "type": kind, "amount": round(amount, 2), "reference": ref, **extra})


def _arrears(company, p: dict, amount: float, ref: str | None) -> None:
    mt: MoneyTrail = company.money
    p["arrears_gbp"] = round(p["arrears_gbp"] + amount, 2)
    mt.arrears_control = round(mt.arrears_control + amount, 2)
    if ref:
        p["unpaid_refs"].append(ref)


def gl(company, date: str, memo: str, lines, source: str, kind: str = "", ref: str = "", actor: str = "finance"):
    """Post to the general ledger (section 17), when the company keeps one."""
    if company.books is not None:
        company.books.post(date, memo, lines, source, actor, kind, ref)


def received_for_arrears(company, p: dict, amount: float, date: str, memo: str, ref: str, source: str) -> float:
    """Money in that pays off a policy's arrears: clears the receivable (anything above it is premium income)."""
    cleared = _clear_arrears(company, p, amount)
    gl(company, date, memo, [("1000", amount), ("1300", -cleared), ("4000", -(round(amount - cleared, 2)))],
       source, "arrears_received", ref)
    return cleared


def _clear_arrears(company, p: dict, amount: float) -> float:
    mt: MoneyTrail = company.money
    amount = min(amount, p["arrears_gbp"])
    p["arrears_gbp"] = round(p["arrears_gbp"] - amount, 2)
    mt.arrears_control = round(mt.arrears_control - amount, 2)
    if p["arrears_gbp"] <= 0.005:
        p["arrears_gbp"], p["unpaid_refs"] = 0.0, []
    return round(amount, 2)


def collection_run(company, profile) -> dict[str, Any]:
    """Step 1. profile(policy_id) -> the payer's {imd_decile}, or None for a visitor's policy."""
    mt: MoneyTrail = company.money
    today, month = company.today, company.today[:7]
    on = collection_date(today)
    pols = company.in_force()
    run = company.orchestrator.run_agent(company.month_id, "collections", inputs={
        "task": "run", "month": month, "collection_date": on,
        "policies": [{"policy_id": p["policy_id"], "premium": p["monthly_premium_gbp"], "mandate": p["mandate"],
                      "last_amount": p["last_amount"], "amount": _due(p), "holiday": p.get("holiday_left", 0) > 0}
                     for p in pols]}).output
    mt.book(on, "dd_credit", run["total_gbp"], f"BACS-{on[:7]}", items=len(run["items"]))
    visitors = {p["policy_id"] for p in pols if p.get("visitor")}
    results = mt.bank.collect(run["items"], profile, on)
    paid, amounts = {}, {r["policy_id"]: r["amount"] for r in results}
    for r in results:
        r["visitor"] = r["policy_id"] in visitors
        p = company.policies[r["policy_id"]]
        paid[r["policy_id"]] = r["paid"]
        if r["paid"]:
            p["last_amount"] = r["amount"]
            continue
        mt.book(on, "dd_unpaid", -r["amount"], r["reference"], code=r["code"])
        _arrears(company, p, r["amount"], r["reference"])
        if r["code"] == "1":
            p["mandate"] = "cancelled"
        elif r["code"] == "B":
            p["mandate"] = "closed"
    billed = round(sum(r["amount"] for r in results) + sum(b["amount"] for b in run["not_collected"]), 2)
    gl(company, on, f"Premiums billed {month}: {len(results) + len(run['not_collected'])} policies",
       [("1300", billed), ("4000", -billed)], "collections.run", "premiums_billed", f"BACS-{on[:7]}")
    credited = round(sum(r["amount"] for r in results), 2)
    gl(company, on, f"Direct Debit file credited by the bank {month}", [("1000", credited), ("1300", -credited)],
       "bank.collection", "dd_credit", f"BACS-{on[:7]}")
    unpaid = round(sum(r["amount"] for r in results if not r["paid"]), 2)
    gl(company, on, f"Unpaid Direct Debits returned {month}: {sum(not r['paid'] for r in results)} items",
       [("1300", unpaid), ("1000", -unpaid)], "bank.unpaid_report", "dd_unpaid", f"BACS-{on[:7]}")
    for b in run["not_collected"]:
        paid[b["policy_id"]] = False
        _arrears(company, company.policies[b["policy_id"]], b["amount"], reference(b["policy_id"], month))
    # Section 14: a policy on a payment holiday isn't collected (and owes nothing this month); an instalment of
    # missed premiums is due with each collection attempt until the plan is repaid.
    for pid in run.get("on_holiday", []):
        p = company.policies[pid]
        paid[pid] = None
        p["holiday_left"] -= 1
        mt.bank.skip(pid)
    for i in run["items"] + run["not_collected"]:
        p = company.policies[i["policy_id"]]
        if p.get("instalments_left", 0) > 0:
            p["instalments_left"] -= 1
            p["deferred_gbp"] = 0.0 if p["instalments_left"] == 0 else round(p["deferred_gbp"] - p["instalment_gbp"], 2)
            if p["instalments_left"] == 0:
                p["instalment_gbp"] = 0.0
    company.ledger.append(case_id=company.month_id, actor="bank", actor_type="external", event="bank.collection",
                          payload={"items": len(results), "unpaid": sum(not r["paid"] for r in results),
                                   "by_reason": _count(r["reason"] for r in results if not r["paid"]),
                                   "not_collected": len(run["not_collected"])})
    return {"run": run, "results": results, "paid": paid, "amounts": amounts}


def _due(p: dict) -> float:
    """This month's collection: the premium plus an instalment of missed premiums, if a plan is running."""
    if p.get("instalments_left", 0) > 0:
        last = p["instalments_left"] == 1
        return round(p["monthly_premium_gbp"] + (p["deferred_gbp"] if last else p["instalment_gbp"]), 2)
    return p["monthly_premium_gbp"]


def _count(xs) -> dict[str, int]:
    out: dict[str, int] = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return out


def reconcile_and_explain(company, results: list[dict]) -> dict[str, Any]:
    """Steps 2 and 3. Returns what the month's journal needs and the policies that cleared their arrears."""
    mt: MoneyTrail = company.money
    today, month = company.today, company.today[:7]
    end = month_end(today)
    owed = [p for p in company.in_force() if p["arrears_gbp"] > 0]
    mt.bank.month_end_items(end, month, [{"policy_id": p["policy_id"], "premium": p["monthly_premium_gbp"],
                                          "arrears_gbp": p["arrears_gbp"], "visitor": p.get("visitor")}
                                         for p in company.in_force()], results,
                            n_items=len(results))
    if month in mt.plant_book_error:  # validation only: a premium posted twice in the books
        mt.book(end, "receipt", 31.17, f"PLANTED-{month}", planted=True)
    first = company.orchestrator.run_agent(company.month_id, "finance", inputs={
        "task": "reconcile", "month": company.month_id, "statement": mt.bank.lines_since(mt._bank_mark),
        "cash_book": mt.cash_book[mt._book_mark:]}).output
    money = {"arrears_received_gbp": 0.0, "premium_reversals_gbp": 0.0, "bank_charges_gbp": 0.0,
             "overpayments_gbp": 0.0, "suspense_received_gbp": 0.0, "suspense_refunded_gbp": 0.0}
    cleared, found = [], []
    receipts = [t for t in first["to_explain"] if t["action"] == "allocate"]
    alloc = []
    if receipts:
        alloc = company.orchestrator.run_agent(company.month_id, "collections", inputs={
            "task": "allocate",
            "receipts": [{"line": t["line"], "date": t["date"], "amount": t["amount"], "reference": t["reference"]}
                         for t in receipts],
            "owed": [{"policy_id": p["policy_id"], "arrears_gbp": p["arrears_gbp"], "references": p["unpaid_refs"]}
                     for p in owed],
            "references": {p["policy_id"]: [reference(p["policy_id"], month)] for p in company.in_force()},
        }).output["allocations"]
    for a in alloc:
        if a["action"] == "clear_arrears":
            p = company.policies[a["policy_id"]]
            received_for_arrears(company, p, a["amount"], a["date"], f"Transfer from customer: {a['policy_id']}",
                                 a["reference"], "collections.allocate")
            money["arrears_received_gbp"] += a["amount"]
            mt.book(a["date"], "direct_credit", a["amount"], a["reference"], policy_id=a["policy_id"])
            if p["arrears_gbp"] == 0:
                cleared.append(p["policy_id"])
                p["mandate"] = "active"  # paying up comes with a new instruction
        elif a["action"] == "refund_overpayment":
            money["overpayments_gbp"] += a["amount"]
            mt.book(a["date"], "direct_credit", a["amount"], a["reference"], policy_id=a["policy_id"])
            mt.book(end, "payment_out", -a["amount"], f"REFUND-{a['reference']}", policy_id=a["policy_id"])
            gl(company, a["date"], f"Paid twice: {a['policy_id']}", [("1000", a["amount"]), ("2200", -a["amount"])],
               "collections.allocate", "overpayment", a["reference"])
            gl(company, end, f"Overpayment refunded: {a['policy_id']}", [("2200", a["amount"]), ("1000", -a["amount"])],
               "finance.payment", "overpayment_refund", f"REFUND-{a['reference']}")
            mt.bank.pay_out(end, a["amount"], f"REFUND-{a['reference']}")
        else:
            money["suspense_received_gbp"] += a["amount"]
            mt.book(a["date"], "direct_credit", a["amount"], a["reference"], suspense=True)
            gl(company, a["date"], f"Money not yet identified: bank line {a['line']}",
               [("1000", a["amount"]), ("2300", -a["amount"])], "collections.allocate", "suspense", a["reference"])
            mt.suspense.append({"line": a["line"], "date": a["date"], "amount": a["amount"],
                                "reference": a["reference"], "opened": today, "decision": None})
            if company.queue is not None:
                company.queue.open("unmatched_receipt", f"BANK-{a['line']}", "collections", "agent", a["date"],
                                   (date.fromisoformat(a["date"]) + timedelta(days=SUSPENSE_DECISION_DAYS)).isoformat(),
                                   amount=a["amount"])
        found.append({"line": a["line"], "action": a["action"], "policy_id": a.get("policy_id"),
                      "matched_by": a.get("matched_by")})
    for t in first["to_explain"]:
        if t["action"] == "reverse_premium":
            pid = _policy_of(company, t["reference"])
            money["premium_reversals_gbp"] += -t["amount"]
            mt.book(t["date"], "dd_indemnity", t["amount"], t["reference"], code="DDIC")
            live = pid and company.policies[pid]["status"] == "in_force"
            gl(company, t["date"], f"Direct Debit Guarantee claim: premium returned{'' if live else ' (policy ended)'}",
               [("1300" if live else "4000", -t["amount"]), ("1000", t["amount"])], "bank.indemnity", "indemnity",
               t["reference"])
            if live:
                _arrears(company, company.policies[pid], -t["amount"], t["reference"])
            found.append({"line": t["line"], "action": "reverse_premium", "policy_id": pid})
        elif t["action"] == "post_expense":
            money["bank_charges_gbp"] += -t["amount"]
            mt.book(t["date"], "bank_charge", t["amount"], t["reference"])
            gl(company, t["date"], "Bank charge", [("5300", -t["amount"]), ("1000", t["amount"])], "bank.charge",
               "bank_charge", t["reference"])
            found.append({"line": t["line"], "action": "post_expense"})
    money["suspense_refunded_gbp"], mt._suspense_refunded = mt._suspense_refunded, 0.0
    money = {k: round(v, 2) for k, v in money.items()}
    return {"first": first, "money": money, "cleared": cleared, "found": found}


def _policy_of(company, ref: str) -> str | None:
    if ref.startswith("LKF") and "-" in ref:
        pid = ref[3:].rsplit("-", 1)[0]
        return pid if pid in company.policies else None
    return None


# The month's payments and receipts with the reinsurer, claimants and suppliers: (journal key, ledger account, memo).
PAYMENTS = (("reinsurance_premium_ceded", "4100", "Reinsurance premium paid (the treaty's share of premiums received)"),
            ("reinsurance_commission", "4110", "Reinsurance commission received"),
            ("claims_paid", "2100", "Claims paid"),
            ("reinsurance_recoveries", "5010", "Reinsurance recoveries received (the treaty's share of claims paid)"),
            ("premium_refunds", "2110", "Premium refunds paid"))
EXPENSE_ACCOUNTS = {"running": "5200", "administration": "5210", "acquisition": "5220"}


def pay_and_close(company, fin: dict[str, Any], col: dict[str, Any], rec: dict[str, Any],
                  before_close=None) -> dict[str, Any]:
    """Steps 4 and 5, after the Finance journal (fin) has run. before_close() runs once the month's money has
    moved, and returns the general ledger's figures for the close (section 17)."""
    mt: MoneyTrail = company.money
    today, month = company.today, company.today[:7]
    end = month_end(today)
    j = fin["journal"]
    tag = month.replace("-", "")
    # Section 19 (planted only): a slow reinsurer owes this month's recoveries instead of paying them.
    held = late = 0.0
    if company.capital is not None:
        from .capital import hold_recoveries, recoveries_due
        held = hold_recoveries(company, j.get("reinsurance_recoveries", 0.0))
        company.assets["cash"] = round(company.assets["cash"] - held, 2)
        for r in recoveries_due(company):
            ref = f"LATE-RECOVERIES-{r['month'].replace('-', '')}"
            mt.book(end, "receipt", r["amount_gbp"], ref)
            mt.bank.receive(end, r["amount_gbp"], ref, "receipt")
            gl(company, end, f"Reinsurance recoveries for {r['month']} received late", [("1000", r["amount_gbp"]),
               ("1400", -r["amount_gbp"])], "finance.payment", "late_recoveries", ref)
            company.assets["cash"] = round(company.assets["cash"] + r["amount_gbp"], 2)
            r["paid"] = end
            late += r["amount_gbp"]
    for key, kind in (("reinsurance_premium_ceded", "out"), ("reinsurance_commission", "in"), ("claims_paid", "out"),
                      ("reinsurance_recoveries", "in"), ("premium_refunds", "out"), ("expenses", "out")):
        amt, ref = j.get(key, 0.0), f"{key.upper()}-{tag}"
        if not amt or (key == "expenses" and fin.get("suppliers_paid_by_run")):  # section 18: paid in the weekly runs
            continue
        if key == "reinsurance_recoveries" and held:  # owed by the reinsurer, not paid (section 19)
            continue
        mt.book(end, "payment_out" if kind == "out" else "receipt", amt, ref)
        (mt.bank.pay_out if kind == "out" else mt.bank.receive)(end, abs(amt), ref,
                                                                 "payment_out" if kind == "out" else "receipt")
    for key, account, memo in PAYMENTS:
        amt = j.get(key, 0.0)
        cash = "1400" if key == "reinsurance_recoveries" and held else "1000"
        gl(company, end, f"{memo} {month}" + (" (owed by the reinsurer)" if cash == "1400" else ""),
           [(cash, amt), (account, -amt)], "finance.payment", key, f"{key.upper()}-{tag}")
    by = fin.get("expenses_by_kind") or {"running": -j.get("expenses", 0.0)}
    if not fin.get("suppliers_paid_by_run"):
        gl(company, end, f"Expenses paid {month}", [(EXPENSE_ACCOUNTS[k], v) for k, v in by.items()]
           + [("1000", j.get("expenses", 0.0))], "finance.payment", "expenses", f"EXPENSES-{tag}")
    # Lapsed policies: arrears written off (a life policy's unpaid premiums are not a debt).
    written_off = 0.0
    for pid in fin["lapses"]:
        p = company.policies[pid]
        written_off += p["arrears_gbp"]
        mt.arrears_control = round(mt.arrears_control - p["arrears_gbp"], 2)
        p["arrears_gbp"], p["unpaid_refs"] = 0.0, []
    # Policies that ended this month for other reasons (claims, cancellations, expiry) also stop owing.
    deferred_off = 0.0
    for p in company.policies.values():
        if p["status"] != "in_force" and p["arrears_gbp"]:
            written_off += p["arrears_gbp"]
            mt.arrears_control = round(mt.arrears_control - p["arrears_gbp"], 2)
            p["arrears_gbp"], p["unpaid_refs"] = 0.0, []
        if p["status"] != "in_force" and p.get("deferred_gbp"):  # section 14: an instalment plan ends with the policy
            deferred_off += p["deferred_gbp"]
            p.update(deferred_gbp=0.0, instalments_left=0, instalment_gbp=0.0, holiday_left=0)
    gl(company, end, f"Unpaid premiums taken off: policies ended {month}", [("4030", written_off), ("1300", -written_off)],
       "credit_control.lapse", "written_off", company.month_id)
    ledger = before_close() if before_close is not None else None
    final = company.orchestrator.run_agent(company.month_id, "finance", inputs={
        "task": "reconcile", "month": company.month_id, "statement": mt.bank.lines_since(mt._bank_mark),
        "cash_book": mt.cash_book[mt._book_mark:]}).output
    bank_movement = round(mt.bank.balance - mt._bank_open, 2)
    old = [s for s in mt.suspense if s["decision"] is None
           and (date.fromisoformat(today) - date.fromisoformat(s["opened"])).days >= SUSPENSE_DECISION_DAYS]
    for s in old:
        if not s.get("review_id"):
            r = company._open_review("suspense_decision", f"SUSPENSE-{s['line']}", "finance",
                                     {"suspense": dict(s), "proposal": "refund to the sender"})
            s["review_id"] = r.review_id
            if company.queue is not None:
                company.queue.close(f"BANK-{s['line']}", today, "passed to the Finance manager")
    facts = {"items_sent": len(col["run"]["items"]), "results_posted": len(col["results"]),
             "unexplained": len(final["unexplained"]), "bank_balance": mt.bank.balance, "book_balance": mt.book_balance,
             "arrears_policies_gbp": round(sum(p["arrears_gbp"] for p in company.policies.values()), 2),
             "arrears_control_gbp": mt.arrears_control, "suspense_items": sum(s["decision"] is None for s in mt.suspense),
             "suspense_over_30_days_undecided": sum(1 for s in old if s.get("review_id") is None),
             "ceded_gbp": -j["reinsurance_premium_ceded"], "ceded_expected_gbp": fin["ceded_gbp"],
             "journal_total_gbp": round(fin["net_cash_flow_gbp"] - held + late, 2), "cash_movement_gbp": bank_movement,
             **({"ledger": ledger} if ledger is not None else {})}
    res = company.orchestrator.run_agent(company.month_id, "finance", inputs={
        "task": "close", "month": company.month_id, "facts": facts})
    close = {**res.output, "facts": facts, "unexplained": final["unexplained"], "signed_by": None}
    mt.closes[company.month_id] = close
    q = company.queue
    if q is not None:  # the close runs on the first working day after month-end
        ran = working_days_after(end, 1)
        q.open("month_end_close", company.month_id, "finance", "agent", end, working_days_after(end, CLOSE_WORKING_DAYS))
        for i, u in enumerate(final["unexplained"]):
            q.open("reconciliation_difference", f"{company.month_id}-DIFF-{i + 1}", "finance", "agent", ran, ran,
                   subject=company.month_id, amount=u["amount"])
        q.close(company.month_id, ran, "closed" if not res.needs_human else "sent to the Chief Finance Officer")
    if res.needs_human:
        r = company._open_review("month_end_close", company.month_id, "finance", close)
        close["review_id"] = r.review_id
    else:
        company.ledger.append(case_id=company.month_id, actor="orchestrator", actor_type="system", event="books.closed",
                              payload={"month": company.month_id, "signed_by": None})
    results = col["results"]
    synth = [r for r in results if not r.get("visitor")]
    first_line = rec["first"]
    # Section 15: how old the arrears are (each policy's arrears by its oldest unpaid premium), and how this month's
    # planted problems were handled.
    by_age = {"0_30": 0.0, "31_60": 0.0, "61_90": 0.0, "over_90": 0.0}
    for p in company.in_force():
        if p["arrears_gbp"] <= 0 or not p["unpaid_refs"]:
            continue
        ym = min(r.rsplit("-", 1)[1] for r in p["unpaid_refs"])
        days = (date.fromisoformat(end) - date(int(ym[:4]), int(ym[4:6]), 1)).days
        k = "0_30" if days <= 30 else "31_60" if days <= 60 else "61_90" if days <= 90 else "over_90"
        by_age[k] = round(by_age[k] + p["arrears_gbp"], 2)
    ids = {ln["line"] for ln in mt.bank.statement[mt._bank_mark:]}
    found = {f["line"]: f for f in rec["found"]}
    planted = [_judge(t, found.get(t["line"])) for t in mt.bank.truth if t["line"] in ids]
    mt.months.append({
        "month": company.month_id, "collection_date": collection_date(today),
        "items": len(results), "collected_gbp": round(sum(r["amount"] for r in results if r["paid"]), 2),
        "unpaid": sum(not r["paid"] for r in results),
        "unpaid_by_reason": _count(r["reason"] for r in results if not r["paid"]),
        "collected_first_time_rate": round(sum(r["paid"] for r in synth) / len(synth), 4) if synth else None,
        "not_collected_no_instruction": len(col["run"]["not_collected"]),
        "advance_notices": len(col["run"]["advance_notices"]),
        "arrears": {"policies": sum(1 for p in company.in_force() if p["arrears_gbp"] > 0),
                    "gbp": mt.arrears_control, "cleared_this_month": len(rec["cleared"]),
                    "written_off_on_lapse_gbp": round(written_off, 2), "by_age_gbp": by_age,
                    "instalment_plans_ended_gbp": round(deferred_off, 2)},
        "reconciliation": {"bank_lines": first_line["lines"], "matched_first_time": first_line["matched"],
                           "explained": rec["found"], "unexplained": final["unexplained"]},
        "suspense": {"items": facts["suspense_items"], "gbp": round(sum(s["amount"] for s in mt.suspense
                                                                         if s["decision"] is None), 2)},
        "money": rec["money"], "lapses": len(fin["lapses"]),
        "planted": {"planted": len(planted), "handled": sum(j != "wrong" for j in planted)},
        "close": {"status": close["status"], "failed": close["failed"], "review_id": close.get("review_id")},
        "balances": {"bank": mt.bank.balance, "books": mt.book_balance},
        # where this month's reconciliation inputs sit, so the desk can publish them (section 15 replay)
        "marks": {"bank": [mt._bank_mark, len(mt.bank.statement)], "book": [mt._book_mark, len(mt.cash_book)]},
    })
    mt._bank_mark, mt._book_mark, mt._bank_open = len(mt.bank.statement), len(mt.cash_book), mt.bank.balance
    if ledger is not None:
        acc = company.books.accounts(company, ledger)
        acc["close"] = {"status": close["status"], "failed": close["failed"], "review_id": close.get("review_id")}
    return close


def sign_close(company, review, reviewer: str, approve: bool, note: str) -> None:
    """The CFO signs a close that didn't pass every check (approve) or sends it back (reject: books stay open)."""
    p = review.proposal
    c = company.money.closes.get(p["month"])
    if approve and c is not None:
        c.update(status="closed_with_sign_off", signed_by=reviewer, note=note)
        # Entries in the books with nothing behind them at the bank are reversed, so next month starts clean.
        mt: MoneyTrail = company.money
        for u in c["unexplained"]:
            if u.get("side") != "books":
                continue
            for e in mt.cash_book:
                if (not e.get("reversed") and e["type"] == u["type"] and e["reference"] == u["reference"]
                        and abs(e["amount"] - u["amount"]) < 0.005):
                    e["reversed"], e["reversed_at"] = True, company.today
                    mt.book(company.today, e["type"], -e["amount"], f"CORRECTION-{e['reference']}", reversed=True,
                            reversed_at=company.today)
                    break
        if company.books is not None:  # section 17: the difference the ledger checks found is corrected
            company.books.correct_planted(p["month"][1:], company.today, reviewer)
            for a in company.books.months:
                if a["month"] == p["month"]:
                    a["close"].update(status="closed_with_sign_off", signed_by=reviewer)
        company.ledger.append(case_id=review.subject_id, actor="orchestrator", actor_type="system", event="books.closed",
                              payload={"month": p["month"], "signed_by": reviewer, "failed": p["failed"]})
        if company.queue is not None:
            for t in company.queue.open_tickets():
                if t["kind"] == "reconciliation_difference" and t["subject"] == p["month"]:
                    company.queue.close(t["ref"], company.today, "corrected, signed by the Chief Finance Officer")
        for m in company.money.months:
            if m["month"] == p["month"]:
                m["close"]["status"] = "closed_with_sign_off"
                m["close"]["signed_by"] = reviewer


def decide_suspense(company, review, reviewer: str, approve: bool) -> None:
    """A Finance manager decides an old suspense item: approve = refund the sender; reject = keep looking."""
    mt: MoneyTrail = company.money
    s = next((x for x in mt.suspense if x.get("review_id") == review.review_id), None)
    if s is None:
        return
    if approve:
        s["decision"] = "refunded"
        ref = f"SUSPENSE-REFUND-{s['line']}"
        mt.book(company.today, "payment_out", -s["amount"], ref)
        mt.bank.pay_out(company.today, s["amount"], ref)
        gl(company, company.today, f"Unidentified money returned to the sender: bank line {s['line']}",
           [("2300", s["amount"]), ("1000", -s["amount"])], "suspense_decision", "suspense_refund", ref)
        mt._suspense_refunded = round(mt._suspense_refunded + s["amount"], 2)
        company.ledger.append(case_id=review.subject_id, actor="orchestrator", actor_type="system",
                              event="suspense.refunded", payload={"line": s["line"], "amount": s["amount"],
                                                                  "signed_by": reviewer})
    else:
        s["review_id"] = None
        s["opened"] = company.today  # looked at again in another 30 days


EXPECTED_ACTION = {"arrears_no_reference": "clear_arrears", "arrears_transfer": "clear_arrears",
                   "duplicate_payment": "refund_overpayment", "guarantee_claim": "reverse_premium",
                   "bank_charge": "post_expense", "unknown_sender": "suspense"}


def _judge(t: dict, f: dict | None) -> str:
    """right, parked (held safely in suspense) or wrong: what the company did with one planted problem."""
    if (f is not None and f["action"] == EXPECTED_ACTION[t["kind"]]
            and (t.get("policy_id") is None or f.get("policy_id") == t["policy_id"])):
        return "right"
    if f is not None and f["action"] == "suspense" and t["kind"] == "arrears_no_reference":
        return "parked"
    return "wrong"


def score_planted(company) -> dict[str, Any]:
    """Compare what the company found with the bank's hidden list of planted problems (validation only)."""
    found = {}
    for m in company.money.months:
        for f in m["reconciliation"]["explained"]:
            found[f["line"]] = f
    by_kind: dict[str, dict[str, int]] = {}
    misses = []
    for t in company.money.bank.truth:
        k = by_kind.setdefault(t["kind"], {"planted": 0, "handled_right": 0, "parked_safely": 0})
        k["planted"] += 1
        f = found.get(t["line"])
        j = _judge(t, f)
        if j == "right":
            k["handled_right"] += 1
        elif j == "parked":
            k["parked_safely"] += 1  # two policies owed the same amount: rules can't tell, so it waits in suspense
        else:
            misses.append({**t, "found": f})
    planted = sum(k["planted"] for k in by_kind.values())
    right = sum(k["handled_right"] for k in by_kind.values())
    parked = sum(k["parked_safely"] for k in by_kind.values())
    return {"planted": planted, "handled_right": right, "parked_safely": parked, "wrong": planted - right - parked,
            "by_kind": by_kind, "misses": misses[:20]}
