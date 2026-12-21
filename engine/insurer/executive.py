"""Build plan section 22: the executive dashboard.

Eight numbers an owner needs, each with a status set by published thresholds (never judgement), and with where it
comes from: the source record, the senior person who owns it, when it was refreshed and how it is checked. The
numbers are read from the same monthly rows as the Company data page (insurer/analytics.py), so the two can never
disagree; tests/test_executive.py checks that.

The file also describes the company's data: every place data is kept, what it holds, how long it is kept, who owns
it and how it is checked (DATA_STORES), and the path data takes from the website to the pages (DATA_PATH).
"""

from __future__ import annotations

from typing import Any

NIGHTLY = "Nightly, 02:07 UK time"
SITE = "https://lifeinsurance.davidalade.com"

STATUS_LABEL = {"on_track": "On track", "watch": "Watch", "act": "Act", "too_early": "Too early to judge",
                "none": "No target yet"}

# Statuses need enough events to mean something: a single complaint or death is not a trend.
MIN_COMPLAINTS_CLOSED = 10
MIN_EXPECTED_DEATHS = 10.0

THRESHOLDS = {
    "solvency": "On track at 150% or more; Watch from 130% to 150%; Act below 130% (the capital ladder, section 19).",
    "own_funds": "No status until the yearly budget (section 20) exists; then against budget.",
    "growth": "On track while the capital ladder allows full sales; Watch when it has halved them; Act when it has stopped them.",
    "collections": "On track at 98% or more collected first time; Watch from 96% to 98%; Act below 96%.",
    "mortality": (f"On track from 0.8 to 1.2; Watch from 1.2 to 1.4 or below 0.7; Act above 1.4. "
                  f"Judged once at least {MIN_EXPECTED_DEATHS:.0f} deaths were expected."),
    "fairness": (f"On track when under half of complaints closed in the last 12 months were upheld; Watch from half to "
                 f"three quarters; Act above three quarters. Judged once at least {MIN_COMPLAINTS_CLOSED} were closed."),
    "people": "On track when no sign-off is waiting from an earlier month; Act when one is.",
    "controls": "On track when every check passes and no alert is open; Watch when a medium alert is open; Act when a check fails or a high alert is open.",
}


def _last(rows: list[dict[str, Any]], key: str):
    return rows[-1].get(key) if rows else None


def _prev(rows: list[dict[str, Any]], key: str):
    return rows[-2].get(key) if len(rows) > 1 else None


def _trend(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    return [{"month": r["month"], "value": r.get(key)} for r in rows[-12:]]


def solvency_status(ratio: float | None) -> str:
    if ratio is None:
        return "too_early"
    return "on_track" if ratio >= 1.5 else "watch" if ratio >= 1.3 else "act"


def collections_status(rate: float | None) -> str:
    if rate is None:
        return "too_early"
    return "on_track" if rate >= 0.98 else "watch" if rate >= 0.96 else "act"


def mortality_status(ae: float | None, expected: float) -> str:
    if ae is None or expected < MIN_EXPECTED_DEATHS:
        return "too_early"
    if ae > 1.4:
        return "act"
    return "watch" if ae > 1.2 or ae < 0.7 else "on_track"


def fairness_status(upheld: int, closed: int) -> str:
    if closed < MIN_COMPLAINTS_CLOSED:
        return "too_early"
    share = upheld / closed
    return "on_track" if share < 0.5 else "watch" if share <= 0.75 else "act"


def growth_status(new_business_share: float | None) -> str:
    if new_business_share is None or new_business_share >= 1:
        return "on_track"
    return "watch" if new_business_share > 0 else "act"


def controls_status(checks_pass: bool, severities: list[str]) -> str:
    if not checks_pass or "high" in severities:
        return "act"
    return "watch" if "medium" in severities else "on_track"


def _tile(id: str, title: str, question: str, status: str, why: str, headline: dict[str, Any],
          extra: list[dict[str, Any]], trend_key: str, rows, *, source: str, owner: str, checked_by: str,
          measures: list[str], detail: str, refresh: str = NIGHTLY, previous=None) -> dict[str, Any]:
    return {"id": id, "title": title, "question": question, "status": status, "status_label": STATUS_LABEL[status],
            "why": why, "thresholds": THRESHOLDS[id], "headline": headline, "previous": previous, "extra": extra,
            "trend": _trend(rows, trend_key), "trend_measure": trend_key, "source": source, "owner": owner,
            "refresh": refresh, "checked_by": checked_by, "measures": measures, "detail": detail}


def _closed_complaints(company, months: int = 12) -> tuple[int, int]:
    """Complaints closed in the last 12 simulated months, and how many were upheld (from the ledger)."""
    marks = list(company.month_marks)
    start = marks[-months] if len(marks) >= months else 0
    closed = [e for e in list(company.ledger)[start:] if e["event"] == "complaint.closed"]
    return sum(1 for e in closed if e["payload"].get("upheld")), len(closed)


def _overdue_reviews(company) -> tuple[int, int]:
    """Sign-offs still waiting, and those waiting from before the latest month began."""
    pending = [r for r in company.reviews.values() if r.status == "pending"]
    month_start = (company.monthly[-1]["month"][1:] + "-01") if company.monthly else ""
    return len(pending), sum(1 for r in pending if r.opened < month_start)


def _profit_this_year(company) -> float | None:
    b = getattr(company, "books", None)
    if b is None or not b.months:
        return None
    year = b.months[-1]["month"][1:5]
    return round(sum(m["profit_gbp"] for m in b.months if m["month"][1:5] == year), 2)


def tiles(company, rows: list[dict[str, Any]], reconciliation: list[dict[str, Any]],
          ledger_verified: bool | None = None) -> list[dict[str, Any]]:
    cap = getattr(company, "capital", None)
    step = cap.step if cap is not None else None
    nb_share = cap.new_business_share if cap is not None else None
    ratio = _last(rows, "solvency_ratio")
    from .agents import capital_rules as rules
    step_text = rules.STEP_TEXT.get(step) if step else None

    upheld, closed = _closed_complaints(company)
    pending, overdue = _overdue_reviews(company)
    risk = (getattr(company, "last_month_reports", {}) or {}).get("risk") or {}
    severities = [a.get("severity") for a in risk.get("alerts", [])]
    checks_pass = (bool(_last(rows, "books_closed")) and all(c["passed"] for c in reconciliation)
                   and (ledger_verified is not False) and not _last(rows, "audit_findings"))
    ae, expected = _last(rows, "actual_to_expected_deaths"), float(getattr(company, "expected_deaths", 0.0) or 0.0)
    profit = _profit_this_year(company)
    year = rows[-1]["month"][1:5] if rows else None

    s_ratio = solvency_status(ratio)
    out = [
        _tile("solvency", "Solvency", "Can we keep every promise, with the buffer the regulator wants?", s_ratio,
              ("Own funds against the buffer the regulator requires. Our appetite is 150%; the regulator's minimum is 100%."
               if ratio is not None else "No valuation yet."),
              {"value": ratio, "unit": "ratio"}, [{"label": "Capital ladder step", "value": step_text, "unit": "text"}],
              "solvency_ratio", rows, previous=_prev(rows, "solvency_ratio"),
              source="The Actuarial team's month-end valuation of every policy, and the Finance team's capital check",
              owner="Chief Finance Officer (the Chief Actuary calculates it)",
              checked_by="Own funds must equal the books to the penny (the month-end close); the valuation is replayed by internal audit",
              measures=["solvency_ratio"], detail=f"{SITE}/how-its-run.html#finance"),
        _tile("own_funds", "Own funds and profit", "Is the company making money?", "none",
              ("What would be left if every promise were settled today. No target until the yearly budget exists."
               if profit is not None else "No accounts yet."),
              {"value": _last(rows, "own_funds_gbp"), "unit": "gbp"},
              [{"label": f"Profit so far in {year}", "value": profit, "unit": "gbp"}],
              "own_funds_gbp", rows, previous=_prev(rows, "own_funds_gbp"),
              source="The books: the trial balance and the own funds bridge, closed each month by the Finance team",
              owner="Chief Finance Officer",
              checked_by="The trial balance must balance and the bridge must add up, or the month does not close",
              measures=["own_funds_gbp"], detail=f"{SITE}/how-its-run.html#finance"),
        _tile("growth", "Policies", "Are we growing?", growth_status(nb_share),
              ("Sales are open in full." if growth_status(nb_share) == "on_track" else
               "The capital ladder has halved new sales." if growth_status(nb_share) == "watch" else
               "The capital ladder has stopped new sales."),
              {"value": _last(rows, "in_force"), "unit": "count"},
              [{"label": "New policies this month", "value": _last(rows, "policies_issued"), "unit": "count"},
               {"label": "Ended this month (lapsed, cancelled or reached the end of the term)",
                "value": sum(_last(rows, k) or 0 for k in ("lapses", "cancellations", "expiries")), "unit": "count"}],
              "in_force", rows, previous=_prev(rows, "in_force"),
              source="Policy records kept by the New customers team, plus visitors' policies from the website",
              owner="Chief Executive", checked_by="Policies in force must equal the book at month-end (Company data check)",
              measures=["in_force", "policies_issued", "lapses", "cancellations", "expiries"],
              detail=f"{SITE}/analytics.html"),
        _tile("collections", "Premiums collected", "Are customers paying?", collections_status(_last(rows, "first_time_collection_rate")),
              "Share of direct debits the bank paid on the collection date.",
              {"value": _last(rows, "first_time_collection_rate"), "unit": "share"},
              [{"label": "Arrears at month end", "value": _last(rows, "arrears_gbp"), "unit": "gbp"}],
              "first_time_collection_rate", rows, previous=_prev(rows, "first_time_collection_rate"),
              source="The Collections team's direct debit run and the bank's returns file",
              owner="Chief Finance Officer",
              checked_by="The bank must agree with the cash book every month; arrears must equal the arrears account",
              measures=["first_time_collection_rate", "arrears_gbp"], detail=f"{SITE}/how-its-run.html#collections"),
        _tile("mortality", "Deaths against expected", "Are our prices right?", mortality_status(ae, expected),
              (f"{expected:.1f} deaths expected so far: too few to judge yet." if expected < MIN_EXPECTED_DEATHS
               else "Deaths so far divided by the deaths our prices assumed. Below 1 means fewer deaths than priced for."),
              {"value": ae, "unit": "ratio"}, [{"label": "Deaths expected so far", "value": round(expected, 1), "unit": "number"}],
              "actual_to_expected_deaths", rows, previous=_prev(rows, "actual_to_expected_deaths"),
              source="Claims records, and the Actuarial team's expected deaths on the pricing basis",
              owner="Chief Actuary",
              checked_by="The Chief Actuary reviews prices every December; a change needs their signature",
              measures=["actual_to_expected_deaths"], detail=f"{SITE}/analytics.html"),
        _tile("fairness", "Customers treated fairly", "Are customers getting good outcomes?", fairness_status(upheld, closed),
              (f"{upheld} of {closed} complaints closed in the last 12 months were upheld." if closed else
               "No complaints closed in the last 12 months."),
              {"value": _last(rows, "complaints_per_1000"), "unit": "per_1000"},
              [{"label": "Complaints upheld, last 12 months", "value": f"{upheld} of {closed}", "unit": "text"},
               {"label": "Customers who may be vulnerable, this month", "value": _last(rows, "vulnerable_customers"), "unit": "count"}],
              "complaints_per_1000", rows, previous=_prev(rows, "complaints_per_1000"),
              source="The Customer service team's record of every contact and complaint",
              owner="Chief Operations",
              checked_by="Every rejected complaint is signed by a person; deadlines are tracked to the day",
              measures=["complaints_per_1000", "complaints_upheld", "vulnerable_customers"],
              detail=f"{SITE}/how-its-run.html#agents"),
        _tile("people", "People in the loop", "Are the humans keeping up?", "act" if overdue else "on_track",
              (f"{overdue} sign-off(s) waiting from an earlier month." if overdue else
               f"No sign-off waiting from an earlier month ({pending} waiting from this month)."),
              {"value": _last(rows, "sign_offs"), "unit": "count"},
              [{"label": "Sign-offs per 100 decisions", "value": _last(rows, "sign_offs_per_100"), "unit": "number"},
               {"label": "Waiting from an earlier month", "value": overdue, "unit": "count"}],
              "sign_offs", rows, previous=_prev(rows, "sign_offs"),
              source="The decision record: every AI decision and every human sign-off, in order",
              owner="Chief Executive (each senior seat owns its own sign-offs)",
              checked_by="Gate A: every required sign-off must come before the step it guards",
              measures=["sign_offs", "sign_offs_per_100"], detail=f"{SITE}/how-its-run.html#decisions"),
        _tile("controls", "Controls", "Can we trust these numbers?", controls_status(checks_pass, severities),
              ("Every check passed." if checks_pass else "A check failed.") +
              (f" {len(severities)} risk alert(s) open: " + ", ".join(sorted(set(s for s in severities if s))) + "."
               if severities else " No risk alerts."),
              {"value": sum(1 for c in reconciliation if c["passed"]), "unit": "count",
               "of": len(reconciliation)},
              [{"label": "Books closed", "value": "Yes" if _last(rows, "books_closed") else "No", "unit": "text"},
               {"label": "Decision record verified", "value": {True: "Yes", False: "No", None: "Not yet"}[ledger_verified], "unit": "text"},
               {"label": "Audit findings this month", "value": _last(rows, "audit_findings"), "unit": "count"},
               {"label": "Risk alerts", "value": _last(rows, "risk_alerts"), "unit": "count"}],
              "risk_alerts", rows,
              source="The month-end close, internal audit's replay of past cases, and the Risk team's monthly checks",
              owner="Head of Internal Audit and Chief Risk Officer",
              checked_by="These are the checks; the decision record's chain of fingerprints is re-verified every night",
              measures=["books_closed", "audit_findings", "risk_alerts"], detail=f"{SITE}/how-its-run.html#company"),
    ]
    return out


DATA_PATH = [
    {"step": "Website", "what": "Visitors apply, change policies, send messages and claim with made-up details.",
     "where": "The customer site and its gateway"},
    {"step": "Website database", "what": "The gateway keeps visitors' records for 90 days, then deletes them.",
     "where": "Cloudflare D1"},
    {"step": "Nightly export", "what": "Visitors' policies leave without names, dates of birth, contact or bank details, under a V- id.",
     "where": "GET /api/book/export"},
    {"step": "The company's night", "what": "16 AI agents run the month for synthetic and visitors' policies; every decision and sign-off goes in the decision record.",
     "where": "The engine, run by GitHub Actions at 02:07"},
    {"step": "Books and valuation", "what": "Journals, the month-end close, the valuation and capital check.",
     "where": "Inside the night's run"},
    {"step": "Published files", "what": "The night's report, the Company data rows, this dashboard's numbers, each agent's decisions.",
     "where": "The ops-data branch of the public repository"},
    {"step": "Pages", "what": "Company data, How it's run and this dashboard read the published files. They store nothing.",
     "where": "lifeinsurance.davidalade.com"},
]

DATA_STORES = [
    {"store": "Website database", "holds": "Visitors' applications, health answers, policies, messages, complaints and claims, all made up",
     "kept": "90 days, then deleted", "owner": "Chief Operations",
     "checked": "Security red-team, privacy review, refusal of anything that looks like real personal data"},
    {"store": "Anonymised book", "holds": "Visitors' policies without names, dates of birth, contact or bank details",
     "kept": "For as long as the policy runs, so the books stay whole after the website deletes it", "owner": "Chief Risk Officer and compliance",
     "checked": "The nightly run refuses an export it cannot read and keeps the last good book"},
    {"store": "Synthetic population", "holds": "People built from the 2021 Census 1% sample, ONS death rates and published health studies",
     "kept": "Rebuilt the same way every night from a fixed seed", "owner": "Chief Actuary",
     "checked": "Totals compared with official figures (validation reports)"},
    {"store": "Decision record", "holds": "Every AI decision, its reasons and inputs, and every human sign-off",
     "kept": "Rebuilt every night from launch; nothing can be edited without breaking the chain", "owner": "Head of Internal Audit",
     "checked": "A chain of fingerprints verified every night; internal audit replays a sample each month"},
    {"store": "The books", "holds": "Double-entry journals for every pound in and out, by account",
     "kept": "Rebuilt every night from launch; each month closed and kept", "owner": "Chief Finance Officer",
     "checked": "Trial balance, bank, arrears, suppliers, reinsurance and own funds agreed every month"},
    {"store": "Published files", "holds": "The night's report, Company data rows and dictionary, dashboard numbers, agents' decisions",
     "kept": "Latest night, plus one history file per night", "owner": "Chief Executive",
     "checked": "Company data must agree with the books and the decision record, or the night is marked not OK"},
]


def executive(company, rows: list[dict[str, Any]], reconciliation: list[dict[str, Any]],
              ledger_verified: bool | None = None) -> dict[str, Any]:
    """The dashboard file: eight tiles, the data path and the data stores."""
    return {"month": rows[-1]["month"] if rows else None, "tiles": tiles(company, rows, reconciliation, ledger_verified),
            "statuses": STATUS_LABEL, "data_path": DATA_PATH, "data_stores": DATA_STORES,
            "method": "docs/executive-dashboard.md"}
