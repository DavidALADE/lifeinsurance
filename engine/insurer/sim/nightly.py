"""The nightly back-office run on the combined book (build plan section 8).

Each night the company runs one more simulated month. Visitors' fictional policies from the live website
(anonymised: no names, dates of birth, contact or bank details) join the synthetic book in the month matching
the night they were set up, and end in the month matching the night they ended on the website (cancelled,
lapsed, expired or claimed). Reserves, solvency, investments, returns to the simulated regulator, Consumer Duty
monitoring and an internal audit sample then run on the combined book, exactly as in the full simulation.

The run is replayed from the start every night with the same seed, so it is deterministic: anyone can rerun
any night from the published book and get the same figures (ledger hashes differ only by clock time).
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from .light import run_full


class VisitorBook:
    def __init__(self, policies: list[dict[str, Any]], launch: str):
        start = date.fromisoformat(launch)
        night = lambda ts: max(0, (date.fromisoformat(ts[:10]) - start).days)  # noqa: E731
        self.joins: dict[int, list[dict]] = {}
        self.ends: dict[int, list[dict]] = {}
        self.skipped = 0
        for v in policies:
            if v.get("age_next_birthday") is None or not v.get("start_date"):
                self.skipped += 1  # policies set up before the age was kept (section 4's first days)
                continue
            self.joins.setdefault(night(v["issued_at"]), []).append(v)
            if v.get("closure"):
                self.ends.setdefault(max(night(v["closure"]["recorded_at"]), night(v["issued_at"])), []).append(v)
        self.adopted = 0

    def apply(self, company, month: int) -> None:
        for v in self.joins.get(month, []):
            company.adopt_visitor_policy(v)
            self.adopted += 1
        for v in self.ends.get(month, []):
            company.end_visitor_policy(v)


def nights_since(launch: str, today: str) -> int:
    return (date.fromisoformat(today) - date.fromisoformat(launch)).days + 1


def run_nightly(policies: list[dict[str, Any]], launch: str, today: str, seed: int = 1,
                applicants_per_month: int = 50, **kw) -> dict[str, Any]:
    nights = nights_since(launch, today)
    book = VisitorBook(policies, launch)
    months = max(nights, 1)
    years = -(-months // 12)
    company, summary = run_full(years=years, applicants_per_month=applicants_per_month, seed=seed,
                                visitors=book, months_override=months, **kw)
    from ..gates import gate_a, gate_b
    entries = list(company.ledger)
    summary["gates"] = {"A": gate_a(entries), "B": gate_b(entries, min_years=3)}
    visitors = [p for p in company.policies.values() if p.get("visitor")]
    reports = getattr(company, "last_month_reports", {})
    last = company.monthly[-1] if company.monthly else {}
    return {
        "night": nights, "date": today, "launch": launch, "simulated_month": last.get("month"),
        "book": {"synthetic_policies": sum(1 for p in company.policies.values() if not p.get("visitor")),
                 "visitor_policies": len(visitors), "visitor_policies_skipped": book.skipped,
                 "visitor_status": dict(Counter(p["status"] for p in visitors)),
                 "in_force": len(company.in_force())},
        "solvency_ratio": last.get("solvency_ratio"), "own_funds_gbp": last.get("own_funds_gbp"),
        "risk_appetite_min_solvency": 1.5,
        "investments_gbp": {k: round(v, 2) for k, v in company.assets.items()},
        "risk": reports.get("risk"), "audit": reports.get("audit"),
        "summary": summary, "monthly": company.monthly,
        "collections": collections_desk(company),
        "finance": finance_desk(company),
        "analytics": (an := analytics_pack(company)),
        "executive": executive_pack(company, an),
    }


def analytics_pack(company) -> dict[str, Any]:
    """Section 16: the monthly dataset, its totals, the check that it agrees with the books, and a rules-written
    commentary on the latest month (the gateway's AI commentary is checked against these same rows)."""
    from .. import analytics as A
    rows = A.monthly_dataset(company)
    return {"rows": rows, "totals": A.totals(rows), "reconciliation": A.reconcile(company, rows),
            "commentary_rules": A.rules_commentary(rows), "method": "docs/analytics.md"}


def executive_pack(company, an: dict[str, Any]) -> dict[str, Any]:
    """Section 22: the executive dashboard's eight numbers, read from the same rows as the Company data page."""
    from ..executive import executive
    return executive(company, an["rows"], an["reconciliation"], ledger_verified=company.ledger.verify().ok)


def finance_desk(company) -> dict[str, Any] | None:
    """Section 17: the Finance desk on How it's run: this month's accounts, the own-funds bridge, the ledger's
    checks against every record, the chart of accounts and the journals behind every figure."""
    from ..books import CHART
    b = company.books
    if b is None or not b.months:
        return None
    last = b.months[-1]
    start, end = last["journal_range"] or [None, None]
    names = {c: v[0] for c, v in CHART.items()}
    journals = [{**j, "lines": [{**ln, "name": names[ln["account"]], "gbp": round(ln["pence"] / 100, 2)} for ln in j["lines"]]}
                for j in b.journals if start and start <= j["id"] <= end]
    return {"month": last, "chart": b.chart(), "journals": journals,
            "history": [{"month": m["month"], "profit_gbp": m["profit_gbp"], "own_funds_gbp": m["own_funds_gbp"],
                         "checks_failed": [k for k, v in m["checks"].items() if not v["agrees"]],
                         "close": m.get("close", {}).get("status"), "journals": m["journals"]} for m in b.months[-24:]],
            "months_checked": len(b.months),
            "months_all_agree": sum(all(v["agrees"] for v in m["checks"].values()) and m["bridge_agrees"] for m in b.months),
            "payables": payables_desk(company),
            "capital": capital_desk(company),
            "method": "docs/finance.md"}


def payables_desk(company) -> dict[str, Any] | None:
    """Section 18: suppliers, this month's invoices and what happened to each, the payment runs, bank detail
    requests and how the planted problems were handled. Every supplier is fictional; bank details are demo values."""
    from ..payables import score_planted
    d = company.payables
    if d is None or not d.months:
        return None
    last = d.months[-1]
    month = last["month"][1:]
    year = month[:4]
    mask = lambda x: ("ending " + x[-4:]) if x else None  # noqa: E731
    inv = [{"number": i["number"], "supplier": i["supplier"], "what": i["what"], "date": i["date"], "amount": i["amount"],
            "status": i["status"], "approved_by": i.get("approved_by"), "due": i["due"], "paid_on": i.get("paid_on"),
            "check": i["check"].get("why"), "reasons": None}
           for i in d.invoices.values() if i["received"][:7] == month or (i["status"] in ("pending",) and i["received"][:7] < month)]
    return {"month": last,
            "suppliers": [{"supplier_id": c["supplier_id"], "name": c["name"], "what": c["what"], "category": c["category"],
                           "basis": c["basis"], "rate": c["rate"], "bank_details": mask(c["bank_details"])}
                          for c in d.contracts.values()],
            "invoices": inv, "runs": d.runs[-8:],
            "requests": [{"request_id": r["request_id"], "supplier_id": r["supplier_id"], "received": r["received"],
                          "status": r["status"], "decided_by": r.get("decided_by")} for r in list(d.requests.values())[-10:]],
            "budget_year": {"year": year, "budget_gbp": d.budget.get(year, {}), "approved_gbp": d.approved.get(year, {})},
            "owed_gbp": d.outstanding(), "planted": score_planted(company), "history": d.months[-12:]}


def capital_desk(company) -> dict[str, Any] | None:
    """Section 19: where the company stands on the capital ladder, the 12-month projection with its stress bands,
    the cash rule, the reinsurance programme and its yearly review, and every action taken with who signed it."""
    from ..agents import capital_rules as rules
    from ..capital import score_shocks
    d = company.capital
    if d is None or not d.checks:
        return None
    last = d.checks[-1]
    review = d.reviews[-1] if d.reviews else None
    return {"month": last["month"], "step": d.step, "step_text": rules.STEP_TEXT[d.step],
            "ladder": [{"step": k, "below": rules.THRESHOLDS.get(k), "text": rules.STEP_TEXT[k],
                        "actions": rules.STEP_ACTIONS[k], "new_business": rules.NEW_BUSINESS_SHARE[k]} for k in rules.STEPS],
            "check": last, "treaty": d.treaty, "treaties": d.treaties[-6:], "actions": d.actions[-12:],
            "review": review, "notifications": d.notifications[-6:], "new_business_share": d.new_business_share,
            "turned_away": d.turned_away, "scales": d.scales,
            "history": [{k: c[k] for k in ("month", "ratio", "step_now", "proposed_step", "projected_min", "treaty")}
                        for c in d.checks[-24:]],
            "shocks": score_shocks(company) if d.shocks else []}


def collections_desk(company) -> dict[str, Any]:
    """Section 13: what the Collections desk on How it's run shows. Synthetic policies only appear under their
    simulation id and visitors' under their public V- id; no names or bank details exist anywhere in the run."""
    from ..money import score_planted
    mt = company.money
    last = mt.months[-1] if mt.months else None
    lines = mt.bank.statement[-200:]
    month = last["month"][1:] if last else None
    return {
        "month": last, "history": mt.months[-24:],
        "statement_this_month": [ln for ln in lines if month and ln["date"].startswith(month)],
        "close_pack": mt.closes.get(last["month"]) if last else None,
        "suspense": [s for s in mt.suspense if s["decision"] is None],
        "planted_problems": score_planted(company),
        "planted_this_month": [t for t in mt.bank.truth if month and any(
            ln["line"] == t["line"] and ln["date"].startswith(month) for ln in lines)],
        "balances": {"bank_gbp": mt.bank.balance, "books_gbp": mt.book_balance},
        "reconciliation_inputs": _rec_inputs(mt, last),
        "queue": queue_desk(company),
        "method": "docs/collections.md",
    }


def _rec_inputs(mt, last) -> dict[str, Any] | None:
    """Section 15: the month's bank statement and cash book exactly as the month-end reconciliation read them, so a
    visitor can rerun it in the browser with problems of their own planted (site/js/reconcile.js)."""
    if not last or "marks" not in last:
        return None
    (a, b), (c, d) = last["marks"]["bank"], last["marks"]["book"]
    keep = ("line", "date", "type", "reference", "amount")
    return {"month": last["month"], "statement": [{k: ln.get(k) for k in keep} for ln in mt.bank.statement[a:b]],
            "cash_book": [as_read(e, last["month"]) for e in mt.cash_book[c:d]]}


def as_read(e: dict, month: str) -> dict[str, Any]:
    """A cash book entry as the month's close read it: a correction the CFO signed later doesn't count yet."""
    rev = bool(e.get("reversed")) and (e.get("reversed_at") or "")[:7] <= month[1:]
    return {"date": e["date"], "type": e["type"], "reference": e["reference"], "amount": e["amount"], "reversed": rev}


def queue_desk(company) -> dict[str, Any] | None:
    """Section 15: the team's work queue. Open tickets, everything opened or closed in the last 30 simulated days,
    and each round's measures. Tickets carry only ids and amounts."""
    q = getattr(company, "queue", None)
    if q is None or not q.rounds:
        return None
    from datetime import date, timedelta
    from ..money import month_end
    today = month_end(q.rounds[-1])
    since = (date.fromisoformat(today) - timedelta(days=30)).isoformat()
    views = [q.view(t, today) for t in q.tickets.values()]
    recent = [v for v in views if v["opened"] >= since or (v["closed"] or "") >= since or v["closed"] is None]
    by_owner: dict[str, dict[str, int]] = {}
    for v in views:
        o = by_owner.setdefault(v["owner"], {"tickets": 0, "open": 0, "on_time": 0, "late": 0, "owner_type": v["owner_type"]})
        o["tickets"] += 1
        o["open"] += v["closed"] is None
        o["on_time"] += v["on_time"] is True
        o["late"] += v["on_time"] is False
    rounds = [{"round": i, "date": d, **q.round_measures(i)} for i, d in enumerate(q.rounds, start=1)]
    open_t = sorted((v for v in views if v["closed"] is None), key=lambda v: v["opened"])
    return {"as_of": today, "open": open_t, "oldest_open": open_t[0] if open_t else None,
            "last_30_days": sorted(recent, key=lambda v: (v["opened"], v["id"]))[-300:],
            "by_owner": by_owner, "rounds": rounds[-24:], "total_tickets": len(views),
            "method": "docs/back-office-pattern.md"}
