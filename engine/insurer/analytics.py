"""Company data and analytics (build plan section 16).

One row per simulated month, one column per measure, built straight from the hash-chained ledger and the month's
published figures, so anyone can rebuild every number from the same seed. MEASURES is the data dictionary: what each
measure means, its unit, how it is worked out and where it comes from. `reconcile` checks the dataset agrees with the
books; `check_commentary` is the rule that rejects any written commentary quoting a number the dataset doesn't hold.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from datetime import date
from typing import Any

# Bacs reason codes as the bank's statement names them (sim/bank.py), shortened for column names.
REASONS = {"Refer to payer": "0", "Instruction cancelled": "1", "Payer deceased": "2", "Account closed": "B"}

LEDGER = "the month's ledger entries"
MONTHLY = "the month's published figures (company.monthly)"
MONEY = "the Collections desk's month (money trail, section 13)"
QUEUE = "the team's work queue (section 15, insurer/queue.py)"
UNIT_GBP = 0.011 / 1000 * 0.79  # Workers AI list price per unit, in £ at the rate used in docs/cost-per-decision.md
TEAM_AGENTS = ("collections", "credit_control", "finance")


def _m(id, group, label, unit, definition, source, headline=False):
    return {"id": id, "group": group, "label": label, "unit": unit, "definition": definition, "source": source,
            "headline": headline}


MEASURES: list[dict[str, Any]] = [
    # Business
    _m("applications", "business", "Applications", "count", "Applications received in the month (case.submitted).", LEDGER, True),
    _m("policies_issued", "business", "Policies issued", "count", "Policies the Onboarding agent issued in the month.", LEDGER, True),
    _m("issue_rate", "business", "Applications that became policies", "share",
       "Policies issued ÷ applications in the same month.", LEDGER),
    _m("uw_accepted", "business", "Accepted at standard rates", "count", "Underwriting decisions: accept.", LEDGER),
    _m("uw_rated", "business", "Accepted with a loading", "count", "Underwriting decisions: rate_up.", LEDGER),
    _m("uw_postponed", "business", "Postponed", "count", "Underwriting decisions: postpone.", LEDGER),
    _m("uw_declined", "business", "Declined", "count", "Underwriting decisions: decline.", LEDGER),
    _m("quotes_not_taken", "business", "Quotes not taken up", "count", "Cases closed as withdrawn: the customer didn't take the quote.", LEDGER),
    _m("new_premium_gbp", "business", "New monthly premium", "gbp", "Sum of the monthly premiums on policies issued in the month.", LEDGER),
    _m("in_force", "business", "Policies in force", "count", "Policies in force at month end, after that month's expiries.", MONTHLY, True),
    _m("lapses", "business", "Lapses", "count", "Policies that ended in the month because premiums weren't paid (policy.status lapsed).", LEDGER),
    _m("cancellations", "business", "Cancellations", "count", "Policies the customer cancelled in the month (policy.status cancelled).", LEDGER),
    _m("expiries", "business", "Policies reaching the end of their term", "count",
       "Policies whose term ended at the month-end (policy.status expired). Policies in force are counted after these.", LEDGER),
    # Money
    _m("premiums_collected_gbp", "money", "Premiums collected", "gbp",
       "Premiums received in the bank in the month, from the Finance agent's journal (premiums_received).", LEDGER, True),
    _m("first_time_collection_rate", "money", "Collected first time", "share",
       "Direct Debits paid on the collection date ÷ Direct Debits presented.", MONEY, True),
    _m("claims_paid_gbp", "money", "Claims paid", "gbp", "Claims settled in the month (claim.settled paid_gbp).", LEDGER, True),
    _m("expenses_gbp", "money", "Expenses", "gbp", "Running expenses plus bank charges in the Finance journal, as a positive figure.", LEDGER),
    _m("net_cash_flow_gbp", "money", "Net cash flow", "gbp", "Money in less money out in the month, after reinsurance.", MONTHLY),
    _m("investment_income_gbp", "money", "Investment income", "gbp", "Income on cash and gilts in the month.", MONTHLY),
    _m("own_funds_gbp", "money", "Own funds", "gbp", "Assets less reserves and risk margin at month end.", MONTHLY),
    _m("solvency_ratio", "money", "Solvency ratio", "ratio",
       "Own funds ÷ solvency capital requirement at month end. The board's floor (risk appetite) is 1.5.", MONTHLY, True),
    # Risk and customers
    _m("actual_to_expected_deaths", "risk", "Deaths against expected (A/E)", "ratio",
       "Deaths so far ÷ deaths the pricing basis expected so far. Below 1 means fewer deaths than priced for.", MONTHLY),
    _m("claims_settled", "risk", "Claims settled", "count", "Claims settled in the month.", LEDGER),
    _m("complaints_opened", "risk", "Complaints received", "count",
       "Customer contacts the Customer Service agent classed as complaints.", LEDGER, True),
    _m("complaints_upheld", "risk", "Complaints upheld", "count", "Complaints closed in the month in the customer's favour.", LEDGER),
    _m("complaints_per_1000", "risk", "Complaints per 1,000 policies", "rate",
       "Complaints received ÷ policies in force × 1,000. The FCA publishes the same measure for insurers every half year.", LEDGER),
    _m("vulnerable_customers", "risk", "Customers flagged as vulnerable", "count",
       "Contacts where the Customer Service agent saw signs of vulnerability.", LEDGER),
    _m("risk_alerts", "risk", "Risk alerts", "count", "Alerts raised by the Risk and Compliance agent.", MONTHLY),
    _m("audit_findings", "risk", "Audit findings", "count", "Exceptions found by Internal Audit's monthly replay sample.", MONTHLY),
    # AI operations
    _m("decisions", "ai", "Decisions", "count", "Decisions written to the ledger by the AI agents.", LEDGER, True),
    _m("decisions_rules", "ai", "Decided by published rules", "count", "Decisions made by an agent's published rules.", LEDGER),
    _m("decisions_ai", "ai", "Decided by an AI model", "count", "Decisions made by a language model.", LEDGER),
    _m("sign_offs", "ai", "Human sign-offs", "count",
       "Reviews by a person at a deliberate human gate (here labelled simulated reviewers).", LEDGER, True),
    _m("sign_offs_per_100", "ai", "Sign-offs per 100 decisions", "rate", "Human sign-offs ÷ decisions × 100.", LEDGER),
    _m("overruled", "ai", "Agent proposals overruled", "count", "Sign-offs where the reviewer did not approve what the agent proposed.", LEDGER),
    _m("ai_cost_gbp", "ai", "AI spend", "gbp",
       "Money spent on AI models. The simulated company decides by published rules and the live website runs on a "
       "free allowance that refuses calls rather than bill them, so this is £0.", LEDGER),
    # Back office teams: Collections (section 13)
    _m("dd_presented", "collections", "Direct Debits presented", "count", "Direct Debits in the month's collection file.", MONEY),
    _m("dd_unpaid", "collections", "Direct Debits unpaid", "count", "Direct Debits the bank returned unpaid.", MONEY),
    _m("unpaid_reason_0", "collections", "Unpaid: refer to payer (0)", "count", "Returned with Bacs reason 0, usually not enough money.", MONEY),
    _m("unpaid_reason_1", "collections", "Unpaid: instruction cancelled (1)", "count", "Returned with Bacs reason 1.", MONEY),
    _m("unpaid_reason_2", "collections", "Unpaid: payer deceased (2)", "count", "Returned with Bacs reason 2.", MONEY),
    _m("unpaid_reason_B", "collections", "Unpaid: account closed (B)", "count", "Returned with Bacs reason B.", MONEY),
    _m("arrears_gbp", "collections", "Arrears", "gbp", "Premiums owed and not yet paid at month end.", MONEY),
    _m("arrears_cleared", "collections", "Arrears cleared", "count", "Policies whose arrears were paid in the month.", MONEY),
    _m("suspense_items", "collections", "Money waiting to be matched", "count", "Payments in suspense at month end.", MONEY),
    _m("unexplained_lines", "collections", "Unexplained bank lines", "count", "Bank or book entries nobody could explain.", MONEY),
    _m("books_closed", "collections", "Books closed", "flag",
       "1 when every month-end check passed (or the Chief Finance Officer signed the close), else 0.", MONEY),
    # Back office teams: Credit control (section 14)
    _m("arrears_cases_opened", "credit", "Arrears cases opened", "count", "Missed premiums that opened a credit control case (credit.opened).", LEDGER),
    _m("arrears_letters", "credit", "Letters sent", "count", "Credit control letters sent (credit.letter): day 1, 7 and 21, and replies.", LEDGER),
    _m("difficulty_flags", "credit", "Signs of difficulty spotted", "count", "Cases newly flagged as showing financial difficulty or vulnerability (credit.flag).", LEDGER),
    _m("support_agreed", "credit", "Support agreed", "count", "Payment holidays, new Direct Debits, lower cover and spread payments agreed (credit.support).", LEDGER),
    _m("payment_holidays", "credit", "Payment holidays agreed", "count", "Support agreed that was a payment holiday.", LEDGER),
    _m("arrears_saved", "credit", "Cases ending with cover kept", "count",
       "Cases closed paid up, paid on the second try, or with support agreed (credit.closed).", LEDGER),
    _m("credit_lapses", "credit", "Lapses after the full process", "count",
       "Policies credit control lapsed after letters, an offer of support and the second line's check (credit.lapsed).", LEDGER),
    _m("reinstatements", "credit", "Policies restarted", "count", "Lapsed policies restarted within 6 months (credit.reinstated).", LEDGER),
    # Running the team (section 15): the Collections and Credit control team's work queue and measures
    _m("collected_on_retry_share", "team", "Collected on the second try", "share",
       "Of premiums collected again on day 10 (Bacs reason 0), the share the bank paid (credit.represented).", LEDGER),
    _m("arrears_0_30_gbp", "team", "Arrears up to 30 days old", "gbp",
       "Arrears at month end on policies whose oldest unpaid premium is up to 30 days old.", MONEY),
    _m("arrears_31_60_gbp", "team", "Arrears 31 to 60 days old", "gbp", "As above, 31 to 60 days old.", MONEY),
    _m("arrears_61_90_gbp", "team", "Arrears over 60 days old", "gbp", "As above, over 60 days old.", MONEY),
    _m("lapse_rate_annual", "team", "Yearly lapse rate", "share",
       "Lapses in the month times 12, divided by policies in force at month end.", LEDGER),
    _m("recon_auto_cleared_share", "team", "Bank lines cleared automatically", "share",
       "Bank lines matched to the books or explained by the rules, as a share of all the month's bank lines.", MONEY),
    _m("recon_days_to_clear", "team", "Days to clear a difference", "days",
       "Average days from opening to closing for unmatched money and reconciliation differences closed in the month (work queue).", QUEUE),
    _m("close_working_day", "team", "Working day the books closed", "days",
       "Working days after month end on which the month-end close finished (by the rules or with the CFO's signature).", QUEUE),
    _m("close_items_open", "team", "Close checks failed", "count", "Month-end checklist items that did not pass.", MONEY),
    _m("saved_rate_difficulty", "team", "Kept cover: customers showing difficulty", "share",
       "Of arrears cases closed in the month saved or lapsed, where the customer showed signs of difficulty: the share saved (Consumer Duty).", LEDGER),
    _m("saved_rate_others", "team", "Kept cover: other customers", "share", "The same for customers who showed no sign of difficulty.", LEDGER),
    _m("team_decisions", "team", "Team decisions", "count",
       "Decisions by the team's agents: collections, credit control, finance and the second line's lapse checks.", LEDGER),
    _m("team_ai_units", "team", "Team AI allowance used", "count",
       "Cloudflare Workers AI units the team's decisions used. The nightly run uses the rules only, so this is 0 there.", LEDGER),
    _m("team_cost_per_decision_gbp", "team", "Team cost per decision", "gbp",
       "AI units times the Workers AI list price ($0.011 per 1,000 units, at £0.79 per $), divided by team decisions.", LEDGER),
    _m("team_people_share", "team", "Team work sent to a person", "share",
       "Work-queue tickets for a person opened in the month, divided by team decisions.", QUEUE),
    _m("planted_caught_share", "team", "Planted problems handled", "share",
       "Problems the simulated bank planted in the month that the team handled as intended (or held safely in suspense).", MONEY),
    _m("queue_opened", "team", "Work opened", "count", "Work-queue tickets opened in the month.", QUEUE),
    _m("queue_closed", "team", "Work closed", "count", "Work-queue tickets closed in the month.", QUEUE),
    _m("queue_open", "team", "Work open at month end", "count", "Tickets still open at month end.", QUEUE),
    _m("queue_oldest_days", "team", "Oldest open item", "days", "Age at month end of the oldest open ticket.", QUEUE),
    _m("queue_due_met_share", "team", "Work done on time", "share",
       "Of tickets falling due in the month, the share closed by then. A person's ticket is due in the next monthly round.", QUEUE),
]

IDS = [m["id"] for m in MEASURES]


def _slices(company) -> list[list[dict[str, Any]]]:
    entries = list(company.ledger)
    marks = list(company.month_marks) + [len(entries)]
    return [entries[marks[i]:marks[i + 1]] for i in range(len(company.month_marks))]


def _r(x, n=2):
    return None if x is None else round(x, n)


def monthly_dataset(company) -> list[dict[str, Any]]:
    """One row per simulated month. Every value is a number (or None where it can't exist yet)."""
    rows = []
    money_months = {m["month"]: m for m in (company.money.months if company.money else [])}
    company._flagged_cases = {e["payload"].get("arrears_case") for e in company.ledger if e["event"] == "credit.flag"}
    for month, entries in zip(company.monthly, _slices(company)):
        ev = Counter(e["event"] for e in entries)
        dec = [e for e in entries if e["event"] == "agent.decision"]
        by = lambda actor: [e["payload"]["output"] for e in dec if e["actor"] == actor]  # noqa: E731
        uw = Counter((o or {}).get("outcome") for o in by("underwriting"))
        issued = [o for o in by("onboarding") if o.get("issued")]
        closed = Counter(e["payload"].get("status") for e in entries if e["event"] == "case.closed")
        status = Counter(e["payload"].get("status") for e in entries if e["event"] == "policy.status")
        journal = next((o["journal"] for o in by("finance") if "journal" in o), {})
        cs = by("customer_service")
        complaints = sum(1 for o in cs if o.get("intent") == "complaint")
        reviews = [e for e in entries if e["event"] == "human.review"]
        impl = Counter(e["payload"].get("implementation") for e in dec)
        mm = money_months.get(month["month"], {})
        support = [e["payload"].get("terms") or {} for e in entries if e["event"] == "credit.support"]
        reasons = Counter({REASONS.get(k, k): v for k, v in (mm.get("unpaid_by_reason") or {}).items()})
        in_force = month["in_force"]
        apps = ev["case.submitted"]
        row = {
            "month": month["month"],
            "applications": apps, "policies_issued": len(issued),
            "issue_rate": _r(len(issued) / apps, 4) if apps else None,
            "uw_accepted": uw["accept"], "uw_rated": uw["rate_up"], "uw_postponed": uw["postpone"], "uw_declined": uw["decline"],
            "quotes_not_taken": closed["withdrawn"],
            "new_premium_gbp": _r(sum(o.get("monthly_premium_gbp") or 0 for o in issued)),
            "in_force": in_force, "lapses": status["lapsed"], "cancellations": status["cancelled"], "expiries": status["expired"],
            "premiums_collected_gbp": _r(journal.get("premiums_received", 0.0)),
            "first_time_collection_rate": mm.get("collected_first_time_rate"),
            "claims_paid_gbp": _r(sum(e["payload"].get("paid_gbp") or 0 for e in entries if e["event"] == "claim.settled")),
            "expenses_gbp": _r(-(journal.get("expenses", 0.0) + journal.get("bank_charges", 0.0))),
            "net_cash_flow_gbp": month["net_cash_flow_gbp"], "investment_income_gbp": month["investment_income_gbp"],
            "own_funds_gbp": month["own_funds_gbp"], "solvency_ratio": month["solvency_ratio"],
            "actual_to_expected_deaths": month["actual_to_expected_deaths"],
            "claims_settled": ev["claim.settled"], "complaints_opened": complaints,
            "complaints_upheld": sum(1 for e in entries if e["event"] == "complaint.closed" and e["payload"].get("upheld")),
            "complaints_per_1000": _r(complaints / in_force * 1000, 2) if in_force else None,
            "vulnerable_customers": sum(1 for o in cs if o.get("vulnerable")),
            "risk_alerts": month["alerts"], "audit_findings": month["audit_findings"],
            "decisions": len(dec), "decisions_rules": impl["rules"], "decisions_ai": len(dec) - impl["rules"],
            "sign_offs": len(reviews), "sign_offs_per_100": _r(len(reviews) / len(dec) * 100, 2) if dec else None,
            "overruled": sum(1 for e in reviews if e["payload"].get("approve") is False),
            "ai_cost_gbp": 0.0,
            "dd_presented": mm.get("items"), "dd_unpaid": mm.get("unpaid"),
            "unpaid_reason_0": reasons["0"], "unpaid_reason_1": reasons["1"], "unpaid_reason_2": reasons["2"],
            "unpaid_reason_B": reasons["B"],
            "arrears_gbp": (mm.get("arrears") or {}).get("gbp"), "arrears_cleared": (mm.get("arrears") or {}).get("cleared_this_month"),
            "suspense_items": (mm.get("suspense") or {}).get("items"),
            "unexplained_lines": len((mm.get("reconciliation") or {}).get("unexplained", [])) if mm else None,
            "books_closed": (1 if (mm.get("close") or {}).get("status", "").startswith("closed") else 0) if mm else None,
            "arrears_cases_opened": ev["credit.opened"], "arrears_letters": ev["credit.letter"], "difficulty_flags": ev["credit.flag"],
            "support_agreed": len(support), "payment_holidays": sum(1 for t in support if t.get("option") == "payment_holiday"),
            "arrears_saved": sum(1 for e in entries if e["event"] == "credit.closed"
                                 and e["payload"].get("outcome") in ("paid_up", "arrangement", "represented")),
            "credit_lapses": ev["credit.lapsed"], "reinstatements": ev["credit.reinstated"],
            **_team(company, len(rows) + 1, month, entries, dec, mm),
        }
        rows.append(row)
    return rows


def _team(company, round_no: int, month: dict, entries: list, dec: list, mm: dict) -> dict[str, Any]:
    """Section 15's measures for one month."""
    from .queue import working_days_between
    rep = [e["payload"].get("paid") for e in entries if e["event"] == "credit.represented"]
    ages = (mm.get("arrears") or {}).get("by_age_gbp") or {}
    rc = mm.get("reconciliation") or {}
    lines = rc.get("bank_lines") or 0
    team = [e for e in dec if e["actor"] in TEAM_AGENTS
            or (e["actor"] == "risk_compliance" and (e["payload"].get("output") or {}).get("case"))]
    units = sum((e["payload"].get("model") or {}).get("units") or 0 for e in team)
    ended = [e["payload"] for e in entries if e["event"] == "credit.closed"
             and e["payload"].get("outcome") in ("paid_up", "arrangement", "represented", "lapsed")]
    flagged = company._flagged_cases if ended else set()
    def saved(group):
        return _r(sum(x["outcome"] != "lapsed" for x in group) / len(group), 4) if group else None
    q = getattr(company, "queue", None)
    qm = q.round_measures(round_no) if q is not None and round_no <= len(q.rounds) else None
    closed = [t for t in q.tickets.values() if t["closed_round"] == round_no] if qm else []
    clear = [(date.fromisoformat(t["closed"]) - date.fromisoformat(t["opened"])).days for t in closed
             if t["kind"] in ("unmatched_receipt", "reconciliation_difference", "suspense_decision")]
    close_t = [t for t in (q.tickets.values() if qm else []) if t["kind"] in ("month_end_close", "close_sign_off")
               and t["subject" if t["kind"] == "close_sign_off" else "ref"] == month["month"] and t["closed"]]
    from .money import month_end
    close_day = (max(working_days_between(month_end(month["month"][1:] + "-01"), t["closed"]) for t in close_t)
                 if close_t else None)
    planted = mm.get("planted") or {}
    return {
        "collected_on_retry_share": _r(sum(bool(x) for x in rep) / len(rep), 4) if rep else None,
        "arrears_0_30_gbp": ages.get("0_30") if mm else None, "arrears_31_60_gbp": ages.get("31_60") if mm else None,
        "arrears_61_90_gbp": (_r(ages.get("61_90", 0) + ages.get("over_90", 0)) if ages else (None if not mm else 0.0)),
        "lapse_rate_annual": _r(sum(1 for e in entries if e["event"] == "policy.status" and e["payload"].get("status") == "lapsed")
                                * 12 / month["in_force"], 4) if month["in_force"] else None,
        "recon_auto_cleared_share": _r((rc.get("matched_first_time", 0) + len(rc.get("explained", []))) / lines, 4) if lines else None,
        "recon_days_to_clear": _r(sum(clear) / len(clear), 1) if clear else None,
        "close_working_day": close_day,
        "close_items_open": len((mm.get("close") or {}).get("failed", [])) if mm else None,
        "saved_rate_difficulty": saved([x for x in ended if x.get("arrears_case") in flagged]),
        "saved_rate_others": saved([x for x in ended if x.get("arrears_case") not in flagged]),
        "team_decisions": len(team), "team_ai_units": units,
        "team_cost_per_decision_gbp": _r(units * UNIT_GBP / len(team), 6) if team else None,
        "team_people_share": _r(qm["people_opened"] / len(team), 4) if qm and team else None,
        "planted_caught_share": _r(planted["handled"] / planted["planted"], 4) if planted.get("planted") else None,
        "queue_opened": qm["opened"] if qm else None, "queue_closed": qm["closed"] if qm else None,
        "queue_open": qm["open"] if qm else None, "queue_oldest_days": qm["oldest_days"] if qm else None,
        "queue_due_met_share": _r(qm["due_met"] / qm["due"], 4) if qm and qm["due"] else None,
    }


def totals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Whole-period figures a reader can recompute from the CSV alone (scripts/recompute_analytics.py does)."""
    s = lambda k: round(sum(r[k] or 0 for r in rows), 2)  # noqa: E731
    presented, unpaid = s("dd_presented"), s("dd_unpaid")
    return {"months": len(rows), "applications": int(s("applications")), "policies_issued": int(s("policies_issued")),
            "premiums_collected_gbp": s("premiums_collected_gbp"), "claims_paid_gbp": s("claims_paid_gbp"),
            "first_time_collection_rate": round(1 - unpaid / presented, 4) if presented else None,
            "complaints_opened": int(s("complaints_opened")), "decisions": int(s("decisions")), "sign_offs": int(s("sign_offs")),
            "in_force_at_end": rows[-1]["in_force"] if rows else 0,
            "lowest_solvency_ratio": min((r["solvency_ratio"] for r in rows), default=None)}


def reconcile(company, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Section 16's nightly check: the dataset's totals must agree with the books and the ledger as a whole."""
    o = company.orchestrator
    entries = list(company.ledger)
    t = totals(rows)
    journals = [e["payload"]["output"]["journal"] for e in entries
                if e["event"] == "agent.decision" and e["actor"] == "finance" and "journal" in e["payload"]["output"]]
    paid_claims = sum(c.get("paid_gbp") or 0 for c in company.claims.values() if c.get("status") == "settled")
    book_end = getattr(company, "in_force_at_month_end", len(company.in_force()))
    checks = [
        ("every_month_has_a_row", len(rows) == len(company.monthly), f"{len(rows)} rows, {len(company.monthly)} months"),
        ("applications_match_cases", t["applications"] == len(o.cases), f"{t['applications']} against {len(o.cases)} cases"),
        ("premiums_match_journals", abs(t["premiums_collected_gbp"] - sum(j.get("premiums_received", 0) for j in journals)) < 0.01,
         f"£{t['premiums_collected_gbp']:,.2f}"),
        ("claims_match_claims_register", abs(t["claims_paid_gbp"] - paid_claims) < 0.01, f"£{t['claims_paid_gbp']:,.2f} against £{paid_claims:,.2f}"),
        ("in_force_matches_book", t["in_force_at_end"] == book_end,
         f"{t['in_force_at_end']} against {book_end} at the last month-end ({len(company.in_force())} now)"),
        ("decisions_match_ledger", t["decisions"] == sum(1 for e in entries if e["event"] == "agent.decision"),
         f"{t['decisions']} decisions"),
        ("sign_offs_match_ledger", t["sign_offs"] == sum(1 for e in entries if e["event"] == "human.review"), f"{t['sign_offs']} sign-offs"),
    ]
    return [{"check": c, "passed": bool(p), "detail": d} for c, p, d in checks]


def to_csv(rows: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=["month", *IDS], lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in ["month", *IDS]})
    return out.getvalue()


# ---- Monthly commentary -------------------------------------------------------------------------------------------

def _fmt(x: float, unit: str) -> str:
    if unit == "gbp":
        return f"£{x:,.0f}"
    if unit == "share":
        return f"{x * 100:.1f}%"
    if unit == "ratio":
        return f"{x:.2f}"
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.2f}"


def rules_commentary(rows: list[dict[str, Any]]) -> str:
    """A plain factual paragraph on the latest month, written by fixed rules. Used when the AI commentary is
    unavailable or fails its checks, and as the baseline the AI version is compared with."""
    if not rows:
        return "No months have run yet."
    r, p = rows[-1], (rows[-2] if len(rows) > 1 else None)
    unit = {m["id"]: m["unit"] for m in MEASURES}

    def move(k):
        if p is None or p.get(k) is None or r.get(k) is None:
            return ""
        d = r[k] - p[k]
        return "" if abs(d) < 1e-9 else (", up from " if d > 0 else ", down from ") + _fmt(p[k], unit[k])

    parts = [f"In {r['month']} the company received {_fmt(r['applications'], 'count')} applications and issued "
             f"{_fmt(r['policies_issued'], 'count')} policies; {_fmt(r['in_force'], 'count')} were in force at month end{move('in_force')}."]
    if r.get("first_time_collection_rate") is not None:
        parts.append(f"It collected {_fmt(r['premiums_collected_gbp'], 'gbp')} of premiums, {_fmt(r['first_time_collection_rate'], 'share')} "
                     f"first time, with {_fmt(r['dd_unpaid'], 'count')} Direct Debits returned unpaid and {_fmt(r['lapses'], 'count')} lapses.")
    parts.append(f"Claims paid were {_fmt(r['claims_paid_gbp'], 'gbp')}. Solvency was {_fmt(r['solvency_ratio'], 'ratio')}{move('solvency_ratio')}, "
                 f"{'above' if r['solvency_ratio'] >= 1.5 else 'below'} the board's floor of 1.50.")
    parts.append(f"Agents made {_fmt(r['decisions'], 'count')} decisions and people signed off {_fmt(r['sign_offs'], 'count')}; "
                 f"{_fmt(r['complaints_opened'], 'count')} complaints came in.")
    return " ".join(parts)


NUMBER = re.compile(r"£?\d[\d,]*(?:\.\d+)?%?")


def _variants(x: float, unit: str) -> set[str]:
    out = set()
    for d in (0, 1, 2):
        out.add(f"{x:,.{d}f}".rstrip("0").rstrip(".") if d else f"{x:,.0f}")
        out.add(f"{x:.{d}f}")
        if unit == "share":
            out.add(f"{x * 100:.{d}f}")
    return {v.replace(",", "") for v in out}


def check_commentary(text: str, rows: list[dict[str, Any]], extra: tuple[float, ...] = (1.5, 1000, 100)) -> dict[str, Any]:
    """Every number in the commentary must be a figure in the last two months of the dataset (in any sensible rounding),
    a month label, or one of a few fixed reference points. Returns the numbers it couldn't find."""
    unit = {m["id"]: m["unit"] for m in MEASURES}
    allowed: set[str] = set()
    for r in rows[-2:]:
        allowed |= set(re.findall(r"\d+", r["month"]))
        for k in IDS:
            if isinstance(r.get(k), (int, float)):
                allowed |= _variants(float(r[k]), unit[k])
    for x in extra:
        allowed |= _variants(float(x), "count")
    unknown = []
    for raw in NUMBER.findall(text):
        n = raw.lstrip("£").rstrip("%").replace(",", "")
        if n not in allowed and n.rstrip("0").rstrip(".") not in allowed:
            unknown.append(raw)
    return {"passed": not unknown, "unknown_numbers": unknown}
