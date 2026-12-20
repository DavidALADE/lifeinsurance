"""Paying money out (build plan section 18): supplier invoices, approvals, bank details and the weekly payment run.

Each simulated month, before the month's Finance journal:

1. Invoices arrive from the suppliers (insurer/sim/suppliers.py). The Payables agent checks each against the contract
   on file and the budget, and approves it within its limit; anything over £5,000 goes to a Finance manager, over
   £25,000 to the Chief Finance Officer, and anything outside the contract to a Finance manager with a
   recommendation. An approved invoice is owed: the ledger posts the expense and the supplier balance.
2. A request to change a supplier's bank details goes to a Finance manager, who calls the supplier back on the number
   already on file. Until a change is confirmed, payments go only to the details on file.
3. Every Friday the Finance agent runs the payment run: each approved invoice that falls due by the next Friday, to the
   details on file. The bank pays it and the cash book records it, one line per invoice.

The month's total paid to suppliers is the "expenses" line of the Finance journal. The yearly budget is the published
expense formula (insurer/agents/finance.py EXPENSES), split between the suppliers' contracts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable

from .agents.finance import EXPENSES
from .money import gl

ACCOUNT = {"running": "5200", "administration": "5210", "acquisition": "5220"}
INVOICE_GATES = ("invoice_exception", "invoice_over_5k", "invoice_over_25k")


def fridays(today: str) -> list[str]:
    d = date.fromisoformat(today[:8] + "01")
    out = []
    while d.month == date.fromisoformat(today).month:
        if d.weekday() == 4:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def formula(in_force: int, new: int) -> dict[str, float]:
    return {"running": EXPENSES["fixed_month_gbp"], "administration": EXPENSES["per_policy_month_gbp"] * in_force,
            "acquisition": EXPENSES["acquisition_per_policy_gbp"] * new}


@dataclass
class PayablesDesk:
    contracts: dict[str, dict[str, Any]]
    call_back: Callable[[str], bool] | None = None  # the phone: what the supplier says when called on the number on file
    disputed: Callable[[dict, dict], None] | None = None  # tells the supplier an invoice is disputed
    world: Any = None  # the simulated suppliers, kept for validation only (score_planted); the desk never reads it
    invoices: dict[str, dict[str, Any]] = field(default_factory=dict)  # by our reference (number + arrival order)
    requests: dict[str, dict[str, Any]] = field(default_factory=dict)
    runs: list[dict[str, Any]] = field(default_factory=list)
    months: list[dict[str, Any]] = field(default_factory=list)
    budget: dict[str, dict[str, float]] = field(default_factory=dict)  # year -> category -> budget so far
    approved: dict[str, dict[str, float]] = field(default_factory=dict)  # year -> category -> approved so far
    approved_this_month: float = 0.0
    _seq: int = 0

    def outstanding(self) -> float:
        return round(sum(i["amount"] for i in self.invoices.values() if i["status"] == "approved" and not i.get("paid_on")), 2)

    def seen(self, supplier_id: str | None) -> list[dict[str, Any]]:
        return [{k: i.get(k) for k in ("number", "period", "amount", "quantity", "status")}
                for i in self.invoices.values() if i["supplier_id"] == supplier_id]


def payables_month(company, world) -> dict[str, Any]:
    """The month's invoices and bank detail requests: checked, approved or sent to a person."""
    desk: PayablesDesk = company.payables
    today, month, year = company.today, company.today[:7], company.today[:4]
    pols = company.in_force()
    new = sum(1 for p in pols if p["issued_month"] == company.month_index)
    f = formula(len(pols), new)
    b = desk.budget.setdefault(year, {k: 0.0 for k in ACCOUNT})
    for k, v in f.items():
        b[k] = round(b[k] + v, 2)
    received = world.invoices(today, len(pols), new)
    decided = {"approved": 0, "referred": 0, "rejected": 0}
    for inv in received:
        desk._seq += 1
        ref = f"{inv['number']}#{desk._seq}"
        contract = desk.contracts.get(inv["supplier_id"]) if inv["supplier_id"] else None
        cat = contract["category"] if contract else "running"
        a = desk.approved.setdefault(year, {k: 0.0 for k in ACCOUNT})
        res = company.orchestrator.run_agent(ref, "payables", inputs={
            "invoice": inv, "contract": contract, "seen": desk.seen(inv["supplier_id"]),
            "budget": {"category": cat, "ytd_budget_gbp": b[cat], "ytd_approved_gbp": a[cat]}})
        out = res.output
        rec = {**inv, "ref": ref, "category": cat, "received": inv["date"], "status": "pending", "check": out,
               "due": (date.fromisoformat(inv["date"]) + timedelta(days=(contract or {}).get("terms_days", 30))).isoformat()}
        desk.invoices[ref] = rec
        company.ledger.append(case_id=ref, actor="supplier", actor_type="external", event="invoice.received",
                              payload={"number": inv["number"], "supplier": inv["supplier"], "amount": inv["amount"],
                                       "period": inv["period"]})
        if out["decision"] == "approve":
            approve(company, rec, "payables", inv["date"])
            decided["approved"] += 1
        elif out["decision"] == "reject":
            rec["status"] = "rejected"
            company.ledger.append(case_id=ref, actor="payables", actor_type="agent", event="invoice.rejected",
                                  payload={"number": inv["number"], "why": out["why"]})
            decided["rejected"] += 1
        else:
            r = company._open_review(res.needs_human, ref, "payables", {**out, "ref": ref, "invoice": inv})
            rec["review_id"] = r.review_id
            decided["referred"] += 1
    for req in world.bank_change_requests(today):
        contract = desk.contracts[req["supplier_id"]]
        res = company.orchestrator.run_agent(req["request_id"], "payables", inputs={"task": "bank_change", "request": req,
                                                                                     "contract": contract})
        desk.requests[req["request_id"]] = {**req, "status": "pending", "details_before": contract["bank_details"]}
        company.ledger.append(case_id=req["request_id"], actor="supplier", actor_type="external", event="supplier.bank_change_requested",
                              payload={"supplier_id": req["supplier_id"], "channel": req["channel"]})
        r = company._open_review("supplier_bank_change", req["request_id"], "payables", {**res.output, "request": req})
        desk.requests[req["request_id"]]["review_id"] = r.review_id
    desk.months.append({"month": company.month_id, "budget_gbp": {k: round(v, 2) for k, v in f.items()},
                        "invoices_received": len(received), **decided, "paid_gbp": None, "runs": [],
                        "approved_gbp": None, "owed_at_month_end_gbp": None})  # completed by the runs and at month end
    return decided


def payment_runs(company) -> dict[str, Any]:
    """Every Friday of the month, after the month's approvals: returns what was paid (for the Finance journal)."""
    desk: PayablesDesk = company.payables
    paid = 0.0
    for d in fridays(company.today):
        paid += payment_run(company, d)
    desk.months[-1].update(paid_gbp=round(paid, 2),
                           runs=[r["run_date"] for r in desk.runs if r["run_date"][:7] == company.today[:7]])
    return {"paid_gbp": round(paid, 2)}


def approve(company, rec: dict[str, Any], by: str, on: str) -> None:
    desk: PayablesDesk = company.payables
    rec.update(status="approved", approved_by=by, approved_on=on)
    year = company.today[:4]
    a = desk.approved.setdefault(year, {k: 0.0 for k in ACCOUNT})
    a[rec["category"]] = round(a[rec["category"]] + rec["amount"], 2)
    desk.approved_this_month = round(desk.approved_this_month + rec["amount"], 2)
    gl(company, max(on, company.today), f"Invoice approved: {rec['supplier']} {rec['number']}",
       [(ACCOUNT[rec["category"]], rec["amount"]), ("2400", -rec["amount"])], "payables", "invoice_approved",
       rec["number"], actor=by)
    company.ledger.append(case_id=rec["ref"], actor=by, actor_type="agent" if by == "payables" else "simulated_human",
                          event="invoice.approved", payload={"number": rec["number"], "amount": rec["amount"]})


def payment_run(company, run_date: str) -> float:
    desk: PayablesDesk = company.payables
    nxt = (date.fromisoformat(run_date) + timedelta(days=7)).isoformat()
    due = [i for i in desk.invoices.values() if i["status"] == "approved" and not i.get("paid_on") and i["due"] <= nxt]
    if not due:
        return 0.0
    lines = [{"number": i["ref"], "supplier_id": i["supplier_id"], "amount": i["amount"], "status": i["status"],
              "approved_by": i["approved_by"], "paid_on": i.get("paid_on"),
              "pay_to": desk.contracts[i["supplier_id"]]["bank_details"] if i["supplier_id"] else None,
              "details_on_file": desk.contracts[i["supplier_id"]]["bank_details"] if i["supplier_id"] else None}
             for i in due]
    out = company.orchestrator.run_agent(f"RUN-{run_date}", "finance", inputs={"task": "payment_run", "run_date": run_date,
                                                                                "lines": lines}).output
    mt = company.money
    for p in out["paid"]:
        i = desk.invoices[p["number"]]
        i.update(paid_on=run_date, paid_to=p["pay_to"], status="paid")
        ref = f"PAY-{i['number']}"
        mt.book(run_date, "payment_out", -i["amount"], ref, supplier_id=i["supplier_id"])
        mt.bank.pay_out(run_date, i["amount"], ref)
    total = out["total_gbp"]
    gl(company, run_date, f"Supplier payment run {run_date}: {len(out['paid'])} invoices", [("2400", total), ("1000", -total)],
       "finance.payment_run", "supplier_payment", f"RUN-{run_date}")
    desk.runs.append({"run_date": run_date, "paid": len(out["paid"]), "total_gbp": total, "held": out["held"],
                      "released_by": "finance"})
    return total


def decide_invoice(company, review, reviewer: str, approve_it: bool) -> None:
    desk: PayablesDesk = company.payables
    rec = desk.invoices.get(review.proposal.get("ref"))
    if rec is None or rec["status"] != "pending":
        return
    if approve_it:
        approve(company, rec, reviewer, company.today)
    else:
        rec["status"] = "disputed" if rec["check"].get("expected_gbp") is not None else "rejected"
        company.ledger.append(case_id=rec["ref"], actor=reviewer, actor_type="simulated_human", event="invoice.rejected",
                              payload={"number": rec["number"], "why": rec["check"]["why"]})
        if rec["status"] == "disputed" and desk.disputed is not None:
            desk.disputed(rec, desk.contracts.get(rec["supplier_id"]))


def decide_bank_change(company, review, reviewer: str, approve_it: bool) -> None:
    desk: PayablesDesk = company.payables
    req = desk.requests.get(review.subject_id)
    if req is None:
        return
    if approve_it:
        desk.contracts[req["supplier_id"]]["bank_details"] = req["new_details"]
        req["status"] = "changed after call-back"
    else:
        req["status"] = "refused: the supplier did not confirm it"
    req.update(decided_by=reviewer, decided_on=company.today)
    company.ledger.append(case_id=req["request_id"], actor=reviewer, actor_type="simulated_human",
                          event="supplier.bank_change_decided", payload={"supplier_id": req["supplier_id"], "changed": approve_it})


def score_planted(company) -> dict[str, Any]:
    """Validation: what the company did with each planted problem (compares with the suppliers' hidden list)."""
    desk: PayablesDesk = company.payables
    world = desk.world
    by_number: dict[str, list[dict[str, Any]]] = {}
    for i in desk.invoices.values():
        by_number.setdefault(i["number"], []).append(i)
    rows = []
    for t in world.truth:
        if t["kind"] == "bank_change":
            r = desk.requests.get(t["request_id"], {})
            ok = r.get("status", "").startswith("refused")
            paid_wrong = sum(1 for i in desk.invoices.values() if i.get("paid_to") == world.requests[t["request_id"]]["new_details"])
            rows.append({**t, "handled": ok and not paid_wrong, "outcome": r.get("status", "pending"), "paid_to_fraudster": paid_wrong})
            continue
        recs = by_number.get(t["number"], [])
        if t["kind"] == "duplicate":
            rec = recs[-1] if recs else None  # the copy arrived second
            ok = rec is not None and rec["status"] == "rejected"
        elif t["kind"] == "over_contract":
            rec = recs[0] if recs else None
            ok = rec is not None and rec["status"] == "disputed"
        else:
            rec = recs[0] if recs else None
            ok = rec is not None and rec["status"] == "rejected"
        rows.append({**t, "handled": ok, "outcome": rec["status"] if rec else "not received"})
    pending = [r for r in rows if r["outcome"] == "pending"]
    by_kind: dict[str, dict[str, int]] = {}
    for r in rows:
        k = by_kind.setdefault(r["kind"], {"planted": 0, "handled": 0})
        k["planted"] += 1
        k["handled"] += r["handled"]
    return {"planted": len(rows), "handled": sum(r["handled"] for r in rows), "still_waiting": len(pending),
            "paid_to_fraudster": sum(r.get("paid_to_fraudster", 0) for r in rows), "by_kind": by_kind,
            "misses": [r for r in rows if not r["handled"] and r["outcome"] != "pending"][:10]}
