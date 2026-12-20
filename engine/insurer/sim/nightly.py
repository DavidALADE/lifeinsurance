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
        "analytics": analytics_pack(company),
    }


def analytics_pack(company) -> dict[str, Any]:
    """Section 16: the monthly dataset, its totals, the check that it agrees with the books, and a rules-written
    commentary on the latest month (the gateway's AI commentary is checked against these same rows)."""
    from .. import analytics as A
    rows = A.monthly_dataset(company)
    return {"rows": rows, "totals": A.totals(rows), "reconciliation": A.reconcile(company, rows),
            "commentary_rules": A.rules_commentary(rows), "method": "docs/analytics.md"}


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
        "method": "docs/collections.md",
    }
