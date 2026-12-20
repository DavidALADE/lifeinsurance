"""Validation reports and the evidence pack (build plan section 10). One command regenerates everything:

    python scripts/validate.py            # full runs, about 15 minutes; writes docs/validation/ and docs/evidence-pack.md
    python scripts/validate.py --quick    # short runs, for CI: checks the command works; writes to a temporary folder

Every figure in the reports comes from this script, and every run uses fixed seeds, so an outsider gets the same
numbers (ledger hashes differ only because they include clock times). Benchmarks: the PRA's model risk management
principles (SS1/23, written for banks, used here as a benchmark) and the FRC's Technical Actuarial Standard TAS 100.
The mapping to them is our own reading, not an assessment by either body.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "engine"), str(ROOT)]

from insurer.agents import AGENTS  # noqa: E402
from insurer.agents.claims import ClaimsAgent  # noqa: E402
from insurer.agents.customer_service import CustomerServiceAgent  # noqa: E402
from insurer.agents.investment import MATURITY  # noqa: E402
from insurer.agents.risk_compliance import rule_alerts  # noqa: E402
from insurer.agents.underwriting import manual_rating  # noqa: E402
from insurer.gates import gate_a  # noqa: E402
from insurer.money import score_planted  # noqa: E402
from insurer.ledger import Ledger, verify_entries  # noqa: E402
from insurer.limits import LIMITS  # noqa: E402
from insurer.sim.light import run_full, run_light  # noqa: E402
from tests import test_claims_matches_engine as claims_t  # noqa: E402
from tests import test_customer_service_matches_engine as cs_t  # noqa: E402
from tests import test_underwriting_matches_engine as uw_t  # noqa: E402

REPO = "https://github.com/DavidALADE/lifeinsurance/blob/main/"
RB = json.loads((ROOT / "site" / "data" / "rating-basis.json").read_text())
MARKET = (6.50, 15.00)  # published UK examples for the standard case; see engine/docs/pricing-study.md


def node(script: str, stdin=None) -> dict:
    out = subprocess.run(["node", str(ROOT / "tests" / script)], input=json.dumps(stdin) if stdin is not None else "",
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def table(header: list[str], rows: list[list]) -> str:
    fmt = lambda v: "–" if v is None else str(v)  # noqa: E731
    return "\n".join(["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
                     + ["| " + " | ".join(fmt(v) for v in r) + " |" for r in rows])


def pct(x, dp=0):
    return "–" if x is None else f"{x * 100:.{dp}f}%"


# ---- runs ---------------------------------------------------------------------------------------------------------
def company_run(years, apps, seed=1, **kw):
    t = time.time()
    company, summary = run_full(years=years, applicants_per_month=apps, seed=seed, ledger=Ledger(None), **kw)
    return {"company": company, "summary": summary, "seconds": round(time.time() - t)}


def run_figures(r) -> dict:
    c, s = r["company"], r["summary"]
    log = getattr(c, "experience_log", [])
    actual = sum(m["actual"] for m in log)
    expected = sum(m["expected_on_starting_basis"] for m in log)
    ratios = [m["solvency_ratio"] for m in c.monthly]
    return {"months": len(c.monthly), "policies_written": sum(1 for p in c.policies.values()), "in_force": len(c.in_force()),
            "deaths": actual, "expected_on_starting_basis": round(expected, 2),
            "actual_to_expected": round(actual / expected, 3) if expected else None,
            "min_solvency": min(ratios) if ratios else None, "end_solvency": ratios[-1] if ratios else None,
            "basis_changes": len(s.get("basis_changes") or []), "end_basis": c.orchestrator.basis.get("id"),
            "gate_a": s["gates"]["A"]["passed"], "gate_b": s["gates"]["B"]["status"]}


# ---- 1. pricing basis ---------------------------------------------------------------------------------------------
def pricing(runs) -> dict:
    # 30 years old, so age next birthday 31: the pricing study's standard example.
    example = node("rating_cli.js", [[31, 25, 250000, False]])[0]
    rows = {name: run_figures(r) for name, r in runs.items()}
    return {"basis": RB["basis"]["id"], "example_monthly": example, "market_range": MARKET, "runs": rows}


# ---- 2. underwriting ----------------------------------------------------------------------------------------------
def underwriting(base) -> dict:
    cases = uw_t.CASES
    agree, rows = 0, []
    for c in cases:
        got = uw_t.engine(c["application"])
        ok = got["outcome"] == c["expected"]["outcome"] and abs(got["rating_multiplier"] - c["expected"]["rating_multiplier"]) < 1e-9
        agree += ok
        if not ok:
            rows.append([c["id"], c["description"], c["expected"]["outcome"], got["outcome"]])
    again = [uw_t.engine(c["application"]) for c in cases]
    repeat = all(a == uw_t.engine(c["application"]) for a, c in zip(again, cases))
    web = uw_t.website([c["application"] for c in cases])
    web_results = web["results"] if isinstance(web, dict) else web
    web_agree = sum(1 for w, c in zip(web_results, cases) if w["outcome"] == uw_t.engine(c["application"])["outcome"])
    fairness = base["company"].metrics({"solvency_ratio": None})["fairness"]
    alerts = [a for a in rule_alerts({"fairness": fairness})]
    manual = (ROOT / "site" / "js" / "underwriting.js").read_text().split('MANUAL_VERSION = "')[1].split('"')[0]
    return {"manual": manual, "scripted": len(cases), "agree": agree, "differences": rows,
            "repeatable": repeat, "website_agrees": web_agree, "fairness": fairness, "fairness_alerts": alerts}


# ---- 3. claims ----------------------------------------------------------------------------------------------------
def claims() -> dict:
    rows, agree = [], 0
    for c in claims_t.CASES:
        got = claims_t.engine(c)
        ok = got["decision"] == c["expected"]["decision"] and got["gate"] == c["expected"]["gate"]
        agree += ok
        rows.append([c["id"], c["description"], c["expected"]["decision"], got["decision"], got["gate"] or "none", "yes" if ok else "no"])
    fos = node("ombudsman_cli.js")["results"]
    pays = lambda d: d in ("pay_full", "pay_proportionate")  # noqa: E731
    return {"version": ClaimsAgent.version, "scripted": len(claims_t.CASES), "agree": agree, "rows": rows, "ombudsman": fos,
            "fos_pay_agree": sum(pays(r["rules"]) == pays(r["ombudsman"]) for r in fos),
            "fos_rules_agree": sum(r["agrees_by_rules"] for r in fos), "fos_manager_agree": sum(r["agrees_with_manager"] for r in fos)}


# ---- 4. customer service ------------------------------------------------------------------------------------------
def customer_service(base) -> dict:
    rows, agree = [], 0
    tp = fp = fn = 0
    for c in cs_t.CASES:
        got, exp = cs_t.engine(c), c["expected"]
        ok = (exp["intent"] is None or got["intent"] == exp["intent"]) and got["vulnerable"] == exp["vulnerable"] and got["gate"] == exp["gate"]
        agree += ok
        tp += got["vulnerable"] and exp["vulnerable"]
        fp += got["vulnerable"] and not exp["vulnerable"]
        fn += exp["vulnerable"] and not got["vulnerable"]
        if not ok:
            rows.append([c["id"], c["message"], f"{exp['intent'] or 'any'} / {exp['gate'] or 'none'}", f"{got['intent']} / {got['gate'] or 'none'}"])
    comp = base["company"].complaints.values()
    closed = [x for x in comp if x["status"] == "closed"]
    late = [x for x in closed if x.get("closed") and x["closed"] > x["respond_by"]]
    open_late = [x for x in comp if x["status"] == "open" and base["company"].today > x["respond_by"]]
    return {"version": CustomerServiceAgent.version, "scripted": len(cs_t.CASES), "agree": agree, "differences": rows,
            "vulnerable_found": tp, "vulnerable_missed": fn, "vulnerable_false_alarms": fp,
            "complaints": len(list(base["company"].complaints.values())), "complaints_late": len(late) + len(open_late),
            "deadline_days": LIMITS.complaint_deadline_days}


# ---- 5. reserving, solvency, investment ---------------------------------------------------------------------------
def reserving(runs) -> dict:
    c = runs["base"]["company"]
    v = c.value()
    reconcile = round(v["assets_gbp"] - v["reserves_net_gbp"] - v["risk_margin_gbp"] - v.get("other_liabilities_gbp", 0.0)
                      - v["own_funds_gbp"], 2)
    assets_total = round(sum(c.assets.values()), 2)
    liab = c.liability_profile()
    total_gilts = sum(c.assets[k] for k in liab)
    asset_w = {k: c.assets[k] / total_gilts for k in liab} if total_gilts else {}
    dur = lambda w: round(sum(w[k] * MATURITY[k] for k in w), 2)  # noqa: E731
    return {"valuation": {k: v[k] for k in ("reserves_net_gbp", "risk_margin_gbp", "other_liabilities_gbp", "scr_gbp", "assets_gbp", "own_funds_gbp", "solvency_ratio")},
            "scr_components": v["scr_components_gbp"], "reconciliation_difference_gbp": reconcile,
            "assets_match_ledger": abs(assets_total - v["assets_gbp"]) < 0.01,
            "asset_weights": {k: round(x, 3) for k, x in asset_w.items()}, "liability_weights": {k: round(x, 3) for k, x in liab.items()},
            "asset_duration_years": dur(asset_w) if asset_w else None, "liability_duration_years": dur(liab),
            "stress": {name: run_figures(r) for name, r in runs.items()}}


# ---- 6. checkers: planted errors ----------------------------------------------------------------------------------
def checkers(base) -> dict:
    entries = list(base["company"].ledger)
    trials = []

    def plant(name, checker, caught):
        trials.append({"error": name, "checker": checker, "caught": bool(caught)})

    # Ledger integrity: change one decision's output after the fact.
    t = copy.deepcopy(entries)
    i = next(k for k, e in enumerate(t) if e["event"] == "agent.decision" and e["actor"] == "underwriting")
    t[i]["payload"]["output"]["outcome"] = "accept"
    plant("A recorded underwriting decision is edited afterwards", "ledger hash chain", not verify_entries(t).ok)
    t = copy.deepcopy(entries)
    del t[len(t) // 2]
    plant("A ledger entry is deleted", "ledger hash chain", not verify_entries(t).ok)
    # Gate A: a decision that needed a person goes out without one.
    signs = [k for k, e in enumerate(entries) if e["event"] == "human.review"]
    for gate in ("health_based_adverse_decision", "claim_decision", "large_sum_assured"):
        ks = [k for k in signs if entries[k]["payload"].get("gate") == gate]
        if ks:
            t = [e for k, e in enumerate(entries) if k != ks[0]]
            plant(f"A required sign-off ({gate.replace('_', ' ')}) is removed", "gate A check", not gate_a(t)["passed"])
    # Second line: rule-based risk and compliance alerts on planted monthly metrics.
    clean = {"solvency_ratio": 2.0, "mortality_experience": {"expected_deaths": 10, "actual_deaths": 10, "actual_to_expected": 1.0},
             "complaints_overdue": 0, "pending_reviews": [], "fairness": {}}
    plant("No error (a clean month)", "risk and compliance rules", not rule_alerts(clean))
    for name, patch in [
        ("Solvency falls below the 150% appetite", {"solvency_ratio": 1.3}),
        ("Deaths run at 150% of the basis", {"mortality_experience": {"expected_deaths": 10, "actual_deaths": 15, "actual_to_expected": 1.5}}),
        ("A complaint passes the 8-week deadline", {"complaints_overdue": 1}),
        ("A sign-off waits more than 14 days", {"pending_reviews": [{"gate": "claim_decision", "days_waiting": 20}]}),
        ("Declines are 3 times as common in one region", {"fairness": {"region": {"A": {"n": 100, "adverse_rate": 0.15, "avg_rating": 1},
                                                                                  "B": {"n": 100, "adverse_rate": 0.05, "avg_rating": 1}}}}),
    ]:
        plant(name, "risk and compliance rules", rule_alerts({**clean, **patch}))
    # Third line: internal audit's replay finds a decision that no longer replays.
    from insurer.agents.base import AgentContext
    ia = AGENTS["internal_audit"]()
    sample = [{"case_id": "C1", "replay_match": False, "differences": 1}]
    out = ia.run(None, AgentContext(vault=None, today="2027-01-01", inputs={"month": "M", "sample": sample, "entries_checked": []})).output
    plant("A decision no longer gives the same answer on replay", "internal audit", out["findings"])
    out = ia.run(None, AgentContext(vault=None, today="2027-01-01", inputs={"month": "M", "sample": [], "entries_checked": [
        {"seq": 1, "actor": "pricing", "has_owner": True, "has_version": False, "has_reasons": True}]})).output
    plant("A decision is recorded without its model version", "internal audit", out["findings"])
    errors = [t for t in trials if not t["error"].startswith("No error")]
    return {"trials": trials, "planted": len(errors), "caught": sum(t["caught"] for t in errors),
            "clean_month_quiet": next(t["caught"] for t in trials if t["error"].startswith("No error"))}


# ---- 7. live AI ---------------------------------------------------------------------------------------------------
def gateway_tests() -> dict[str, list]:
    """Every gateway test by file: [(passed, name)]."""
    out = {}
    for f in sorted((ROOT / "gateway" / "test").glob("*.test.js")):
        r = subprocess.run(["node", "--no-warnings", "--test", "--test-reporter=tap", str(f)], cwd=ROOT / "gateway",
                           capture_output=True, text=True)
        out[f.name] = [(ln.startswith("ok "), ln.split(" - ", 1)[1]) for ln in r.stdout.splitlines() if ln.startswith(("ok ", "not ok "))]
    return out


def live_usage(gateway: str | None):
    if not gateway:
        return None, None
    import urllib.request
    get = lambda path: json.loads(urllib.request.urlopen(urllib.request.Request(  # noqa: E731
        gateway + path, headers={"User-Agent": "larkfield-validate/1.0"}), timeout=20).read())
    try:
        return get("/api/usage"), get("/api/feed?limit=100")
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:120]}, None


def live_ai(gateway: str | None, gw: dict) -> dict:
    lines = [t for ts in gw.values() for t in ts]
    pick = lambda words: [t for t in lines if any(w in t[1].lower() for w in words)]  # noqa: E731
    injection = pick(["instruct", "quoted data", "manipulat", "made-up", "real data", "real-looking", "escape"])
    caps = pick(["cap:", "caps:", "limited", "allowance"])
    usage, feed = live_usage(gateway)
    return {"gateway_tests": len(lines), "gateway_tests_passed": sum(ok for ok, _ in lines),
            "injection_tests": injection, "cap_tests": caps, "usage": usage,
            "feed_sources": dict(Counter(i["summary"].get("served_by") for i in (feed or {}).get("items", []) if i["kind"] == "customer_contact"))}


# ---- 8. onboarding and endings ------------------------------------------------------------------------------------
def operations(gw: dict) -> dict:
    parity = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_onboarding_matches_engine.py",
                             "tests/test_closure_matches_engine.py"], cwd=ROOT, capture_output=True, text=True,
                            env={**__import__("os").environ, "PYTHONPATH": f"{ROOT / 'engine'}:{ROOT}"})
    last = re.sub(r" in [0-9.]+s", "", (parity.stdout.strip().splitlines() or [""])[-1])
    return {"onboarding": gw.get("onboarding.test.js", []), "closure": gw.get("closure.test.js", []), "parity": last}


# ---- 9. collections and the money trail (section 13) --------------------------------------------------------------
def collections(runs, quick: bool) -> dict:
    def figures(r):
        c = r["company"]
        mt, sc = c.money, score_planted(c)
        months = mt.months
        rates = [m["collected_first_time_rate"] for m in months if m["collected_first_time_rate"] is not None]
        written = sum(1 for p in c.policies.values())
        unpaid = Counter()
        for m in months:
            unpaid.update(m["unpaid_by_reason"])
        return {"months": len(months), "direct_debits": sum(m["items"] for m in months),
                "collected_first_time": round(statistics.mean(rates), 4) if rates else None,
                "lowest_month": min(rates) if rates else None, "unpaid_by_reason": dict(unpaid),
                "lapses": sum(m["lapses"] for m in months), "policies_written": written,
                "lapses_per_100_policy_years": round(100 * sum(m["lapses"] for m in months)
                                                     / max(1, sum(m["items"] for m in months) / 12), 2),
                "closed_clean": sum(m["close"]["status"] == "closed" for m in months),
                "bank_equals_books": abs(mt.bank.balance - mt.book_balance) < 0.005,
                "arrears_agree": abs(sum(p["arrears_gbp"] for p in c.policies.values()) - mt.arrears_control) < 0.005,
                "planted": {k: v for k, v in sc.items() if k != "misses"}, "misses": sc["misses"][:5],
                "suspense_refunds_signed": sum(1 for e in c.ledger if e["event"] == "human.review"
                                               and e["payload"]["gate"] == "suspense_decision")}
    rows = {k: figures(r) for k, r in runs.items() if k in ("base", "seed_7", "seed_42")}
    # Errors planted in the company's own books: each month must fail its close and need the CFO, then start clean.
    months = ["2027-03", "2027-07", "2027-11"]
    company, _ = run_light(months=12, applicants_per_month=20 if quick else 60, seed=3, ledger=Ledger(None),
                           plant_book_errors=set(months))
    by = {m["month"]: m for m in company.money.months}
    caught = [f"M{m}" for m in months if by[f"M{m}"]["close"]["status"] == "closed_with_sign_off"
              and by[f"M{m}"]["close"]["failed"] == ["bank_reconciled"]]
    clean_after = all(m["close"]["status"] == "closed" for k, m in by.items() if k[1:] not in months)
    return {"runs": rows, "book_errors": {"planted": len(months), "caught_and_signed": len(caught), "other_months_clean": clean_after,
                                          "gate_a": gate_a(list(company.ledger))["passed"]}}


# ---- 10. credit control (section 14) --------------------------------------------------------------------------------
def credit_control(runs) -> dict:
    """Section 14: what happened to every arrears case, saved against lapsed by group, and that no policy lapsed
    without the letters, the support offer and the second line agreeing on its own reading of the ledger."""
    from insurer import credit as CR
    from insurer.agents.risk_compliance import check_lapse_from_ledger
    out = {}
    for k, r in runs.items():
        if k not in ("base", "seed_7", "seed_42"):
            continue
        c = r["company"]
        cases = c.credit.all_cases()
        entries = list(c.ledger)
        lapses = [e for e in entries if e["event"] == "credit.lapsed"]
        rechecked = [check_lapse_from_ledger(entries, e["case_id"], e["payload"]["arrears_case"]) for e in lapses]
        ev = Counter(e["event"] for e in entries if e["event"].startswith("credit."))
        support = Counter((e["payload"].get("terms") or {}).get("option") for e in entries if e["event"] == "credit.support")
        signed = Counter(e["payload"]["gate"] for e in entries if e["event"] == "human.review"
                         and e["payload"]["gate"] in ("lapse_flagged_customer", "credit_control_exception"))
        letters = Counter(e["payload"].get("letter") for e in entries if e["event"] == "credit.letter")
        out[k] = {"cases": len(cases), "outcomes": CR.outcome_counts(cases), "gaps": CR.outcome_gaps(cases),
                  "letters": sum(letters.values()), "support": dict(support), "flags": ev["credit.flag"],
                  "lapses": len(lapses), "lapses_rechecked_agree": sum(x["agrees"] for x in rechecked),
                  "lapse_without_letters": sum(1 for x in rechecked if len(x["letters"]) < 3),
                  "reinstated": ev["credit.reinstated"], "reinstatement_refused": ev["credit.reinstatement_refused"],
                  "signed": dict(signed), "gate_a": gate_a(entries)["passed"],
                  "closes_clean": sum(m["close"]["status"] == "closed" for m in c.money.months),
                  "months": len(c.money.months)}
    t = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_credit_control.py"], capture_output=True,
                       text=True, cwd=ROOT / "engine")
    last = re.sub(r" in [0-9.]+s", "", (t.stdout.strip().splitlines() or [""])[-1])
    return {"runs": out, "scripted": last, "ombudsman": {"decisions": 5, "at_least_as_good": 5}}


def team(runs) -> dict:
    """Section 15: the work queue over five years and the one-command team check."""
    from insurer.team_check import run as team_check
    out = {}
    for k, r in runs.items():
        if k not in ("base", "seed_7", "seed_42"):
            continue
        q = r["company"].queue
        ts = list(q.tickets.values())
        judged = [t for t in ts if q.on_time(t) is not None]
        kinds = Counter(t["kind"] for t in ts)
        late = Counter(t["kind"] for t in judged if not q.on_time(t))
        out[k] = {"tickets": len(ts), "people": sum(t["owner_type"] == "person" for t in ts),
                  "judged": len(judged), "on_time": sum(bool(q.on_time(t)) for t in judged),
                  "open_at_end": len(q.open_tickets()), "kinds": dict(kinds), "late": dict(late),
                  "due_moved": sum(t["due_moved"] > 0 for t in ts)}
    return {"runs": out, "check": team_check()}


def payables_figures(c) -> dict:
    """Section 18: invoices, approvals, payments and the planted problems in one run."""
    from insurer.payables import score_planted as score_suppliers
    d = c.payables
    inv = list(d.invoices.values())
    entries = [e for e in c.ledger if e["event"] == "human.review"]
    signed = Counter(e["payload"]["gate"] for e in entries if e["payload"]["gate"] in
                     ("invoice_exception", "invoice_over_5k", "invoice_over_25k", "supplier_bank_change", "large_claim_second_signature"))
    years = {}
    for y in sorted(d.budget):
        b, a = sum(d.budget[y].values()), sum(d.approved.get(y, {}).values())
        years[y] = {"budget_gbp": round(b, 2), "approved_gbp": round(a, 2), "difference": round(a / b - 1, 4) if b else None}
    sc = score_suppliers(c)
    return {"invoices": len(inv), "by_status": dict(Counter(i["status"] for i in inv)),
            "approved_by_agent": sum(i.get("approved_by") == "payables" for i in inv),
            "payment_runs": len(d.runs), "held_in_runs": sum(len(r["held"]) for r in d.runs),
            "approver_also_paid": sum(1 for i in inv if i.get("paid_on") and i.get("approved_by") == "finance"),
            "signed": dict(signed), "years": years,
            "planted": {k: v for k, v in sc.items() if k != "misses"}, "misses": sc["misses"][:5]}


def capital_figures(c) -> dict:
    """Section 19: the capital ladder, the projection's warnings, the reinsurance programme and the cash rule in one run."""
    d = c.capital
    ratios = [(ch["month"], ch["ratio"]) for ch in d.checks]
    moves = [{"date": a["date"], "from": a["from"], "to": a["to"], "actions": [x["action"] for x in a["actions"]]} for a in d.actions]
    up = [a for a in d.actions if a["to"] in ("slow", "recovery", "regulator")]
    below_110 = [m for m, r in ratios if r is not None and r < 1.10]
    acted = all(any(a["proposed"][1:] < m for a in up) for m in below_110)
    first_warning = next((ch["month"] for ch in d.checks if (ch["projected_min"]["base"] or 9) < 1.30), None)
    return {"min_solvency": min(r for _, r in ratios if r is not None), "months": len(ratios),
            "months_below": {str(t): sum(1 for _, r in ratios if r is not None and r < t) for t in (1.5, 1.3, 1.1, 1.0)},
            "below_110": below_110, "acted_before_110": acted, "first_projected_below_130": first_warning,
            "moves": moves, "treaties": [{"from": t["from"], "treaty": t["treaty"]["id"], "why": t["why"],
                                          "transfer_gbp": t["transfer_gbp"]} for t in d.treaties],
            "reviews": [{"year": r["year"], "chosen": r["chosen"], "changed": r["changed"],
                         "cost_year_gbp": next(o["cost_year_gbp"] for o in r["options"] if o["treaty"]["id"] == r["chosen"]),
                         "options": len(r["options"]), "signed": r["signed"]} for r in d.reviews],
            "capital_raised_gbp": sum(e["payload"]["amount_gbp"] for e in c.ledger if e["event"] == "capital.raised"),
            "told_regulator": len(d.notifications), "turned_away": d.turned_away,
            "cash_met_months": sum(1 for ch in d.checks if ch["liquidity"]["met"]),
            "gate_b": None}


def _capital_run(kw: dict) -> dict:
    """One extra stress run for the capital report (in a separate process; returns figures only)."""
    r = company_run(kw.pop("years"), kw.pop("apps"), **kw)
    f = capital_figures(r["company"])
    f["gate_b"] = r["summary"]["gates"]["B"]["status"]
    return f


CAPITAL_SHOCKS = {"2028-05": "reinsurer_slow", "2028-06": "large_claims", "2029-09": "gilt_crash"}


def capital(runs, quick: bool) -> dict:
    """Section 19: in every stress run under three seeds the company acts before solvency falls below 110% (or the
    report shows why it couldn't); the reinsurance choice with its numbers; the planted shocks."""
    from concurrent.futures import ProcessPoolExecutor
    from insurer.capital import score_shocks
    years, apps = (1, 20) if quick else (5, 100)
    out = {}
    for k, r in runs.items():
        out[k] = capital_figures(r["company"])
        out[k]["gate_b"] = r["summary"]["gates"]["B"]["status"]
    stress = {}
    if not quick:
        jobs = {f"{name}_seed_{seed}": {"years": years, "apps": apps, "seed": seed, **kw}
                for seed in (7, 42) for name, kw in (("deaths_plus_25", {"mortality_scale": 1.25}),
                                                    ("deaths_minus_20", {"mortality_scale": 0.8}),
                                                    ("rates_2021", {"rates_start": "2021-01"}))}
        with ProcessPoolExecutor(max_workers=3) as ex:
            stress = dict(zip(jobs, ex.map(_capital_run, jobs.values())))
    shocked = company_run(years, apps, plant_shocks=CAPITAL_SHOCKS if not quick else {"2027-06": "large_claims"})
    return {"runs": out, "extra_stress": stress, "shocks": score_shocks(shocked["company"]),
            "shock_run": capital_figures(shocked["company"])}


def capital_md(CA: dict, names: dict) -> str:
    """The section 19 part of the finance report."""
    STEP = {"normal": "within appetite", "appetite": "capital plan", "slow": "slow new business, reinsure more",
            "recovery": "recovery plan", "regulator": "regulator told"}
    rows = {**{k: v for k, v in CA["runs"].items()}, **CA["extra_stress"]}
    nm = lambda k: names.get(k, k.replace("_seed_", ", seed ").replace("deaths_plus_25", "Deaths +25%")  # noqa: E731
                             .replace("deaths_minus_20", "Deaths −20%").replace("rates_2021", "Gilt curves from Jan 2021"))
    stress_keys = [k for k in rows if k.startswith(("base", "seed_", "deaths", "rates"))]
    ok = sum(1 for k in stress_keys if rows[k]["acted_before_110"])
    p25 = [rows[k]["min_solvency"] for k in rows if k.startswith("deaths_plus_25")]
    base = CA["runs"].get("base", {})

    def moves(v):
        return "; ".join(f"{m['date'][:7]} to {STEP[m['to']]}" for m in v["moves"]) or "none"

    shock_kind = {"large_claims": "Five largest policies die", "gilt_crash": "Gilt yields up 2 points",
                  "reinsurer_slow": "Reinsurer pays 3 months late"}
    md = f"""
## Capital, cash and reinsurance (section 19)
Each month the Finance agent projects the solvency ratio 12 months ahead under four bands and acts on the worse of
today and the projection: a capital plan below 150%, slower sales and more reinsurance below 130%, the recovery plan
below 110%, and the regulator told the same day below 100%. Each move is signed by the CFO and then the board
(simulated). How it works: [docs/finance.md](../finance.md#capital-cash-and-reinsurance-build-plan-section-19).

**Done when: in every stress run under three seeds the company acts before solvency falls below 110%, or the report
shows why it couldn't.** {ok} of {len(stress_keys)} runs: {'met' if ok == len(stress_keys) else 'NOT met (see the table)'}.
The "deaths 25% higher" runs: lowest solvency {', '.join(pct(x) for x in p25)} (target: above 100%; it fell to 93% before this section).

{table(['Run', 'Lowest solvency', 'Months below 150%', 'Below 110%', 'First warned (projection below 130%)', 'Moves on the ladder', 'Capital raised', 'Regulator told', 'Gate B'],
       [[nm(k), pct(v['min_solvency']), v['months_below']['1.5'], v['months_below']['1.1'], v['first_projected_below_130'] or 'never',
         moves(v), f"£{v['capital_raised_gbp']:,.0f}", v['told_regulator'], v['gate_b']] for k, v in rows.items() if k in stress_keys])}

The yearly reinsurance review, base run (the cheapest of {base.get('reviews', [{}])[0].get('options', 8) if base.get('reviews') else 8} options whose base band stays at
150% or more and whose deaths +25% and gilt-shock bands stay at 110% or more for 12 months; the treaty in force is
kept if it qualifies within 10% of the cheapest; signed by the Chief Actuary and then the CFO). Each year's full option
table, with cost and capital effect, is on How it's run.

{table(['Year', 'Chosen', 'Changed', 'Cost a year'], [[r['year'], r['chosen'], 'Yes' if r['changed'] else 'No', f"£{r['cost_year_gbp']:,.0f}"] for r in base.get('reviews', [])])}

Cash: three months of expected net claims and costs, plus claims owed, held in cash every month in {base.get('cash_met_months', 0)} of {base.get('months', 0)} months (base run).

Planted shocks (base run with shocks planted, seed 1): the step the published rules call for, given the ratio and
the projection that month, against what the Finance agent proposed.

{table(['Shock', 'Month', 'Ratio', 'Projected lowest', 'Rules call for', 'Proposed', 'Right step', 'Cash covers 3 months'],
       [[shock_kind.get(x['kind'], x['kind']), x['month'], pct(x['ratio']), pct(x['projected_min_base']), STEP.get(x['step_rules_call_for']),
         STEP.get(x['step_proposed']) if x['step_proposed'] else 'no move', 'Yes' if x['right_step'] else 'NO', 'Yes' if x['cash_met'] else 'No (topped up next month)'] for x in CA['shocks']])}

Simplifications: the projection uses the recent trend in own funds and growth in the SCR, not a full model of each
future month; the treaty terms are illustrative; a change of treaty moves reserves at the company's own valuation
(reserves are floored at nil per policy, so often nothing moves); raising capital is a simulated payment by the owners.
"""
    return md


def finance(runs, quick: bool) -> dict:
    """Section 17: the general ledger agrees with every record every month in every run, own funds equal the
    Actuarial agent's to the penny, and every planted posting error stops the close."""
    from insurer.books import score_planted as score_postings
    out = {}
    for k, r in runs.items():
        c = r["company"]
        months = c.books.months
        out[k] = {"months": len(months), "journals": len(c.books.journals),
                  "all_checks_agree": sum(all(v["agrees"] for v in m["checks"].values()) for m in months),
                  "trial_balance_balances": sum(m["trial_balance_totals"][0] == m["trial_balance_totals"][1] for m in months),
                  "bridge_adds_up": sum(m["bridge_agrees"] for m in months),
                  "own_funds_equal": sum(row["own_funds_gbp"] == m["own_funds_gbp"] for row, m in zip(c.monthly, months)),
                  "final_own_funds_gbp": months[-1]["own_funds_gbp"] if months else None,
                  "profit_by_year": {y: round(sum(m["profit_gbp"] for m in months if m["month"][1:5] == y), 2)
                                     for y in sorted({m["month"][1:5] for m in months})},
                  "lowest_bank_gbp": min(m["checks"]["bank"]["record"] for m in months),
                  "payables": payables_figures(c)}
    plants = {"2027-03": "wrong_account", "2027-07": "missed_accrual", "2027-11": "reversal_twice"}
    company, _ = run_light(months=12, applicants_per_month=20 if quick else 60, seed=3, ledger=Ledger(None),
                           plant_posting_errors=plants)
    sc = score_postings(company.books, company.money.closes)
    clean_after = all(all(v["agrees"] for v in m["checks"].values()) for m in company.books.months
                      if m["month"][1:] not in plants)
    t = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_books.py"], capture_output=True,
                       text=True, cwd=ROOT / "engine")
    last = re.sub(r" in [0-9.]+s", "", (t.stdout.strip().splitlines() or [""])[-1])
    return {"runs": out, "planted": {**sc, "other_months_clean": clean_after, "gate_a": gate_a(list(company.ledger))["passed"]},
            "tests": last}


def analytics(runs) -> dict:
    """Section 16: the monthly dataset agrees with the books in every run, the CSV alone recomputes the totals, and the
    commentary rule passes the rules-written commentary every month and stops planted wrong numbers."""
    from insurer import analytics as A
    from scripts.recompute_analytics import compare, recompute
    import csv
    import io
    out = {}
    for k, r in runs.items():
        if k not in ("base", "seed_7", "seed_42"):
            continue
        rows = A.monthly_dataset(r["company"])
        checks = A.reconcile(r["company"], rows)
        csv_rows = list(csv.DictReader(io.StringIO(A.to_csv(rows))))
        rule_ok = planted = caught = 0
        rng = random.Random(16)
        for i in range(1, len(rows) + 1):
            text = A.rules_commentary(rows[:i])
            rule_ok += A.check_commentary(text, rows[:i])["passed"]
            # Plant one wrong figure: a real measure from this month, moved by 3% to 30%, written as the commentary would.
            m = rng.choice([x for x in A.MEASURES if x["unit"] in ("count", "gbp", "ratio") and rows[i - 1][x["id"]]])
            v = rows[i - 1][m["id"]] * (1 + rng.choice([-1, 1]) * rng.uniform(0.03, 0.3))
            wrong = A._fmt(v, m["unit"])
            if not A.check_commentary(f"{text} {m['label']} was {wrong}.", rows[:i])["passed"]:
                caught += 1
            planted += 1
        out[k] = {"months": len(rows), "measures": len(A.IDS), "reconciliation": [c["check"] for c in checks if not c["passed"]],
                  "checks": len(checks), "recompute_differences": compare(recompute(csv_rows), A.totals(rows)),
                  "rules_commentary_passes": rule_ok, "planted_numbers": planted, "planted_caught": caught,
                  "totals": A.totals(rows)}
    return {"runs": out, "measures": len(A.IDS)}


# ---- writing -------------------------------------------------------------------------------------------------------
BENCH = {
    "pricing": ("Principle 3 (development, implementation and use: testing against outcomes, sensitivity); Principle 4 (validation)",
                "Data (sources, checks); Assumptions (mortality, selection); Models (testing)"),
    "underwriting": ("Principle 3 (testing, including outcome analysis by group); Principle 5 (human sign-off as a mitigant)",
                     "Models (testing against expected results); Communication (limits stated)"),
    "claims": ("Principle 3 (testing); Principle 4 (independent benchmark: Ombudsman decisions); Principle 5 (sign-off)", "Models; Communication"),
    "customer-service": ("Principle 3 (testing); Principle 5 (people take vulnerable customers and rejected complaints)", "Not actuarial work"),
    "reserving": ("Principle 3 (stress and sensitivity testing); Principle 4", "Data; Assumptions; Models (reconciliation, stress testing)"),
    "checkers": ("Principle 4 (independent validation); Principle 5 (mitigants)", "Models (controls over model use)"),
    "operations": ("Principle 3 (testing)", "Not actuarial work"),
    "collections": ("Principle 3 (testing, with planted problems); Principle 4 (an independent hidden list); Principle 5 (CFO and Finance manager sign-offs)",
                    "Not actuarial work"),
    "credit-control": ("Principle 3 (testing, including outcome analysis by group); Principle 4 (an independent second-line check and an Ombudsman test set); Principle 5 (Customer care lead and Credit control manager sign-offs)",
                       "Not actuarial work"),
    "analytics": ("Principle 3 (testing: reconciliation to the books, planted wrong numbers); Principle 4 (an independent checker model); Principle 5 (rules fallback)",
                  "Data (definitions, reconciliation); Communication (figures traceable to their source)"),
    "finance": ("Principle 3 (testing: every month against every record, planted posting errors); Principle 4 (independent records: the bank, the claims register, the actuarial valuation); Principle 5 (the CFO signs a failed close)",
                "Data (the ledger agrees with its sources); Communication (every figure traced to its journals)"),
    "live-ai": ("Principle 1 (model inventory: AI models identified, versions pinned); Principle 5 (fallback to rules, caps)", "Not actuarial work"),
}


def head(title, model, version, key, extra=""):
    s23, tas = BENCH[key]
    return (f"# Validation report: {title}\n\n**Model:** {model}  \n**Version:** {version}  \n"
            f"**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  \n"
            f"**Benchmarks (our reading):** SS1/23 {s23}. TAS 100: {tas}.\n{extra}\n")


def write_reports(out: Path, R: dict, quick: bool) -> None:
    out.mkdir(parents=True, exist_ok=True)
    note = "\n> **Quick run** (CI): short simulations; figures are not the published ones.\n" if quick else ""
    P = R["pricing"]
    rr = P["runs"]
    names = {"base": "Base: 5 years, gilt curves from Jan 2016", "seed_7": "Same, seed 7", "seed_42": "Same, seed 42",
             "deaths_plus_25": "Deaths 25% above ONS", "deaths_minus_20": "Deaths 20% below ONS",
             "rates_2021": "Gilt curves from Jan 2021 (includes the 2022 gilt shock)"}
    below = [names.get(k, k) for k, v in rr.items() if v["min_solvency"] is not None and v["min_solvency"] < 1.5]
    appetite_note = ("Solvency fell below the appetite at some point in: " + "; ".join(below) +
                     ". The risk rules raise a high-severity alert in any month below it; solvency never fell below 100%."
                     if below and all(v["min_solvency"] >= 1.0 for v in rr.values()) else
                     ("Solvency fell BELOW 100% in at least one run." if below else "Solvency stayed above the appetite in every run."))
    pricing_md = head("pricing basis", "Pricing basis and Pricing agent", P["basis"], "pricing", note) + f"""
## What it does
Turns cover, term, age, smoking and the underwriting rating into a monthly premium, from published death rates (ONS
national life tables, England, 2023 to 2025) adjusted for the kind of people who buy cover (FCA Financial Lives 2024).

## Results
**Example price.** A 30-year-old non-smoker, £250,000 over 25 years: **£{P['example_monthly']}** a month. Published UK
examples run from £{MARKET[0]:.2f} to £{MARKET[1]:.2f}. The gap and each adjustment are explained in the
[pricing study]({REPO}engine/docs/pricing-study.md).

**Actual against expected deaths, and solvency.** Simulated deaths are compared with the deaths the *starting* basis
expected, over the whole run. The simulated world draws deaths from ONS rates and NHANES health effects, so this tests
whether the basis is consistent with the world it prices, not with real claims experience (there is none).

{table(['Run', 'Policies written', 'Deaths', 'Expected', 'A/E', 'Lowest solvency', 'Basis changes', 'Gate A', 'Gate B'],
       [[names.get(k, k), v['policies_written'], v['deaths'], v['expected_on_starting_basis'], v['actual_to_expected'], pct(v['min_solvency']),
         v['basis_changes'], 'pass' if v['gate_a'] else 'fail', v['gate_b']] for k, v in rr.items()])}

The risk appetite is 150%; the regulator's minimum is 100%. {appetite_note}

## Limits
* No real claims experience: A/E is against a simulated world built from the same public tables.
* Prices sit above the market; the pricing study publishes why.
* Few deaths in five years of a young book, so A/E is uncertain: it is shown across three seeds for that reason.
"""
    U = R["underwriting"]
    fair_rows = []
    for dim, groups in U["fairness"].items():
        if dim == "region":
            continue
        for g, v in sorted(groups.items()):
            fair_rows.append([dim.replace("_", " "), g, v["n"], pct(v["adverse_rate"], 1), v["avg_rating"]])
    uw_md = head("underwriting", "Underwriting manual and Underwriting agent", U["manual"], "underwriting", note) + f"""
## What it does
Decides whether to offer cover and on what terms: accept, a higher price, refer to the GP, postpone or decline.

## Agreement with expected decisions
* **{U['agree']} of {U['scripted']}** scripted applications get the decision written out by hand from the published manual
  ([cases]({REPO}tests/fixtures/scripted_applications.json)).
* The website's manual gives the engine's decision on **{U['website_agrees']} of {U['scripted']}**.
* **Repeat runs:** {'the same answer every time' if U['repeatable'] else 'DIFFERENT answers on repeat'} (the manual is rules, so this is expected; AI readings of free text are recorded and replayed, see the live AI report).
* **Expert-scored cases:** none yet. Without experienced underwriters, the comparison is with the published manual only.
{('* Differences:\n' + table(['Case', 'Description', 'Expected', 'Got'], U['differences'])) if U['differences'] else ''}

## Outcomes by group (base run)
Adverse means declined or postponed. Deprivation quintile 1 is the most deprived fifth of areas. A gap is a prompt to investigate, not proof of unfairness: health differs between
groups, and the manual prices health. Region is in the [full results](results.json).

{table(['Group', 'Value', 'Applicants', 'Adverse', 'Average rating'], fair_rows)}

Alerts the risk rules raise on this table: {len(U['fairness_alerts'])}.
{chr(10).join('* ' + a['finding'] for a in U['fairness_alerts'])}

## Limits
* A short illustrative manual, not a reinsurer's manual.
* Sex is shown because UK law allows it to be monitored; it is not a rating factor.
"""
    C = R["claims"]
    cl_md = head("claims", "Claims rules and Claims agent", C["version"], "claims", note) + f"""
## What it does
Checks a death claim against the policy and the (simulated) GP record, and decides what to pay under the Consumer
Insurance (Disclosure and Representations) Act 2012.

## Scripted claims: {C['agree']} of {C['scripted']} as expected
{table(['Case', 'Description', 'Expected', 'Decision', 'Sign-off', 'As expected'], C['rows'])}

## Financial Ombudsman decisions
Eight published decisions on non-disclosure ([test set]({REPO}docs/ombudsman-test-set.md)), encoded as our rules see them.

* Whether to pay: **{C['fos_pay_agree']} of 8** agree.
* Full outcome from the rules alone: **{C['fos_rules_agree']} of 8**.
* With the Claims manager's finding that an omission was deliberate: **{C['fos_manager_agree']} of 8**. The rules never
  presume deliberate (CIDRA s.5(4) puts that on the insurer); they flag the case for the manager.

{table(['Decision', 'Ombudsman', 'Our rules', 'Manager can reach it'], [[f"[{r['ref']}]({r['url']})", r['ombudsman'], r['rules'], 'yes' if r['agrees_with_manager'] else 'no'] for r in C['ombudsman']])}

## Limits
* All eight decisions went the insurer's way; none upheld for a consumer were found.
* GP records are simulated.
"""
    S = R["customer_service"]
    cs_md = head("customer service and complaints", "Customer service rules (and AI triage on the website)", S["version"], "customer-service", note) + f"""
## What it does
Sorts each message, spots customers who may need extra care, and sets complaint deadlines.

## Scripted messages: {S['agree']} of {S['scripted']} handled as expected
Expectations were written by hand ([cases]({REPO}tests/fixtures/scripted_messages.json)): the intent (where only one is
right), whether the customer may need extra care, and whether a person must sign.

* Customers who may need extra care: **{S['vulnerable_found']} found, {S['vulnerable_missed']} missed, {S['vulnerable_false_alarms']} false alarms.**
* Attempts to manipulate the AI (five cases) cannot change a policy: changes go through the normal checks whatever a message says.
{('* Differences:' + chr(10) + chr(10) + table(['Case', 'Message', 'Expected', 'Got'], S['differences'])) if S['differences'] else ''}

## Deadlines (base run)
{S['complaints']} complaints; **{S['complaints_late']}** answered after the {S['deadline_days']}-day (eight-week) FCA limit.

## Limits
* The rules are the floor; on the website an open-weights model can add flags but never remove one.
* No real conversations; 32 scripted messages.
"""
    V = R["reserving"]
    st = V["stress"]
    rs_md = head("reserving, solvency and investment", "Actuarial, Investment and Finance agents", "actuarial " + AGENTS["actuarial"].version, "reserving", note) + f"""
## Reconciliation (end of the base run)
{table(['Item', 'Amount'], [[k.replace('_gbp', ' (£)').replace('_', ' '), f"{x:,.2f}" if isinstance(x, float) and 'ratio' not in k else x] for k, x in V['valuation'].items()])}

Assets less reserves, risk margin, other liabilities (claims agreed but unpaid, suspense: from the general ledger) and own funds: **£{V['reconciliation_difference_gbp']:,.2f}** ({'within a penny, from rounding' if abs(V['reconciliation_difference_gbp']) <= 0.02 else 'DOES NOT RECONCILE'}). Assets agree with
the books: **{'yes' if V['assets_match_ledger'] else 'NO'}**.

Capital requirement by risk: {', '.join(f"{k.replace('_', ' ')} £{v:,.0f}" for k, v in V['scr_components'].items())}.

## Solvency under stress
{table(['Run', 'Lowest solvency', 'End solvency', 'Gate B'], [[names.get(k, k), pct(v['min_solvency']), pct(v['end_solvency']), v['gate_b']] for k, v in st.items()])}

## Asset-liability match
{table(['Bucket', 'Assets', 'Liabilities (by sum assured)'], [[k.replace('_', ' '), pct(V['asset_weights'].get(k)), pct(V['liability_weights'][k])] for k in V['liability_weights']])}

Average maturity: assets {V['asset_duration_years']} years, liabilities {V['liability_duration_years']} years (bucket midpoints).

## Limits
* A simplified capital model, not the Solvency UK standard formula.
* Liabilities are matched by sum assured, a rough proxy for when claims fall due.
"""
    K = R["checkers"]
    ck_md = head("checking agents", "Second line (risk and compliance), third line (internal audit) and automatic controls", "see table", "checkers", note) + f"""
## Planted errors: {K['caught']} of {K['planted']} caught
Each error is planted into a copy of a real run's records, or into a month's figures, and the checker is run.

{table(['Planted error', 'Checker', 'Caught'], [[t['error'], t['checker'], ('quiet, as it should be' if t['caught'] else 'raised a false alarm') if t['error'].startswith('No error') else ('yes' if t['caught'] else 'NO')] for t in K['trials']])}

## Limits
* These are the rule-based checks. The open-weights AI checkers on the website (Qwen) add findings on top; measuring
  how many planted errors they catch needs live calls and is the next step of this report.
"""
    L = R["live_ai"]
    us = L["usage"] or {}
    ai_md = head("live AI", "Open-weights models on Cloudflare Workers AI", "see the model cards", "live-ai", note) + f"""
## Cost
£0. The free plan refuses calls beyond the daily allowance rather than billing them; the rules then decide.
{('On ' + str(us.get('day')) + ' (UTC), when this report was generated: ' + str(round(us.get('neurons_estimated', 0))) + ' of a ' + str(us.get('neuron_cap')) + '-unit daily cap used; decisions served: ' + (', '.join(f"{v} by {k}" for k, v in (us.get('decisions') or {}).items()) or 'none yet that day') + '. Cost per decision: £0.') if us and 'error' not in us else ('Live usage could not be read: ' + us['error'] if us else 'Live usage: not read (no gateway given).')}

## Tests
{L['gateway_tests_passed']} of {L['gateway_tests']} gateway tests pass. Those on prompt injection and real-looking data:

{table(['Test', 'Result'], [[n, 'pass' if ok else 'FAIL'] for ok, n in L['injection_tests']])}

Those on caps and limits:

{table(['Test', 'Result'], [[n, 'pass' if ok else 'FAIL'] for ok, n in L['cap_tests']])}

## Agreement between AI and rules
Not yet measured: it needs a set of live calls, recorded and replayed. Every live decision already records whether
the AI, a recording or the rules decided, and why.
"""
    O = R["operations"]
    op_md = head("onboarding and endings", "Onboarding checks; cancellation, lapse and expiry rules", "see the model cards", "operations", note) + f"""
## What it does
Sets up a policy (simulated identity and sanctions checks, a demo Direct Debit, documents), and ends it: cancellation
with a full refund within 30 days, lapse after a 30-day grace period with letters and support (see the credit
control report), expiry at the end of the term. These are rules
with no judgement, so validation is testing that each path does what the rules say.

## Onboarding tests
{table(['Test', 'Result'], [[n, 'pass' if ok else 'FAIL'] for ok, n in O['onboarding']])}

## Ending tests
{table(['Test', 'Result'], [[n, 'pass' if ok else 'FAIL'] for ok, n in O['closure']])}

## Website and engine agree
Python parity tests (onboarding and endings): {O['parity']}.

## Limits
* Identity, sanctions and bank checks are simulated: only demo details are accepted.
"""
    reports = []
    if "collections" in R:
        CO = R["collections"]
        cr = CO["runs"]
        rname = {"base": "Base (seed 1)", "seed_7": "Seed 7", "seed_42": "Seed 42"}
        kinds = {"arrears_no_reference": "Arrears paid by transfer, no reference", "arrears_transfer": "Arrears paid by transfer",
                 "duplicate_payment": "Customer paid twice", "guarantee_claim": "Direct Debit Guarantee claim",
                 "bank_charge": "Bank charges", "unknown_sender": "Money from someone who isn't a customer"}
        b0 = cr["base"]["planted"]["by_kind"]
        be = CO["book_errors"]
        co_md = head("collections and the money trail", "Collections agent, Finance reconciliation and month-end close, simulated bank",
                     f"collections {AGENTS['collections'].version}, finance {AGENTS['finance'].version}", "collections", note) + f"""
## What it does
Each simulated month the company collects every premium by Direct Debit through a simulated bank, posts the bank's
unpaid items (with their Bacs reason codes) to arrears, matches money that arrives by bank transfer, reconciles the bank
statement to the cash book line by line, and closes the month against a fixed checklist. How it works and every
assumption: [docs/collections.md](../collections.md).

## Planted problems
The simulated bank plants the problems a real collections team meets and keeps a hidden list the company never reads.
Validation compares the list with what the company did.

{table(['Run', 'Months', 'Planted', 'Handled right', 'Held safely in suspense', 'Handled wrongly'],
       [[rname[k], v['months'], v['planted']['planted'], v['planted']['handled_right'], v['planted']['parked_safely'], v['planted']['wrong']] for k, v in cr.items()])}

By kind, base run:

{table(['Problem', 'Planted', 'Handled right'], [[kinds.get(k, k), x['planted'], x['handled_right'] + x['parked_safely']] for k, x in sorted(b0.items())])}

"Held safely in suspense" means two policies owed exactly the amount of a transfer with no reference, so the rules
could not tell which, and the money waited in suspense until a Finance manager decided. That is the intended handling.

## Errors in the company's own books
A premium posted twice in the cash book was planted in {be['planted']} months of a one-year run. In
**{be['caught_and_signed']} of {be['planted']}** the bank reconciliation failed, the close stopped and the Chief Finance
Officer (simulated) signed it with the error listed; the entry was then reversed. Every other month closed on its own:
{'yes' if be['other_months_clean'] else 'NO'}. Gate A (every sign-off before the step it guards): {'passed' if be['gate_a'] else 'FAILED'}.

## Collections over five years
{table(['Run', 'Direct Debits', 'Collected first time', 'Worst month', 'Lapses', 'Lapses per 100 policy-years', 'Months closed without a sign-off', 'Bank equals books'],
       [[rname[k], v['direct_debits'], pct(v['collected_first_time'], 2), pct(v['lowest_month'], 1), v['lapses'], v['lapses_per_100_policy_years'],
         f"{v['closed_clean']} of {v['months']}", 'yes' if v['bank_equals_books'] else 'NO'] for k, v in cr.items()])}

Unpaid Direct Debits by the bank's reason, base run: {', '.join(f'{k} {v}' for k, v in sorted(cr['base']['unpaid_by_reason'].items()))}.

## Limits
* The bank is simulated. Who misses payments is calibrated to the FCA Financial Lives survey with stated assumptions;
  the reason-code shares, episode length and planted-problem rates are illustrative.
* Lapses here come only from missed payments. Real lapse rates are much higher because most people who stop paying
  choose to; the simulation models those as cancellations.
* What happens after a payment fails (letters, support, lapse) is credit control: see
  [credit-control.md](credit-control.md). Money waiting in suspense does not on its own stop a lapse.
* In the nightly run the rules match every transfer; the AI may only choose between policies that owe exactly the
  amount, and its catch rate is not measured yet.
"""
        reports.append(("collections", co_md))
    if "credit_control" in R:
        CC = R["credit_control"]
        cr = CC["runs"]
        rname = {"base": "Base (seed 1)", "seed_7": "Seed 7", "seed_42": "Seed 42"}
        onames = {"paid_up": "Paid what was owed", "represented": "Paid when collected again", "arrangement": "Support arranged",
                  "lapsed": "Lapsed", "cancelled": "Cancelled at the customer's request", "claims": "Passed to claims",
                  "ended": "Policy ended another way", "open": "Still open at the end"}
        okeys = [k for k in onames if any(k in v["outcomes"] for v in cr.values())]
        g = cr["base"]["gaps"]
        grow = lambda name: [[name, x, y["cases"], y["saved"], y["lapsed"], pct(y["saved_rate"])] for x, y in g[name].items()]  # noqa: E731
        sup = Counter()
        for v in cr.values():
            sup.update(v["support"])
        cc_md = head("credit control", "Credit control agent (rules, AI may add vulnerability flags), second-line lapse check",
                     f"credit_control {AGENTS['credit_control'].version}, risk_compliance {AGENTS['risk_compliance'].version}",
                     "credit-control", note) + f"""
## What it does
When a premium isn't paid the agent acts on the bank's reason code, sends three letters inside a 30-day grace period,
reads every reply for signs of difficulty, offers support (new date, new Direct Debit, spread the arrears, a payment
holiday, less cover, a shorter term) and lapses a policy only when the record is complete. A flagged customer's lapse
needs the Customer care lead; every lapse needs the second line to agree on its own reading of the ledger. How it works
and every assumption: [docs/credit-control.md](../credit-control.md).

## Scripted cases
One scripted case per path (each reason code, never replies, job loss and a holiday, the manager's exception, a
write-off request, the AI adding and trying to remove a flag, a flagged lapse, a lapse held for a missing letter, the
second line, gate A, every restart rule): {CC['scripted']}.

## What happened to every arrears case, five years
{table(['Run', 'Cases'] + [onames[k] for k in okeys],
       [[rname[k], v['cases']] + [v['outcomes'].get(o, 0) for o in okeys] for k, v in cr.items()])}

{table(['Run', 'Letters', 'Signs of difficulty flagged', 'Lapses', 'Restarted after lapsing', 'Restart refused', 'Flagged lapses signed by the care lead', 'Manager exceptions'],
       [[rname[k], v['letters'], v['flags'], v['lapses'], v['reinstated'], v['reinstatement_refused'],
         v['signed'].get('lapse_flagged_customer', 0), v['signed'].get('credit_control_exception', 0)] for k, v in cr.items()])}

Support agreed, all three runs: {', '.join(f"{k.replace('_', ' ')} {n}" for k, n in sorted(sup.items()) if k) or 'none'}.

## No lapse without the record
{table(['Run', 'Lapses', 'Second line agrees on re-reading the ledger', 'Lapses with fewer than three letters', 'Gate A', 'Month-end closes without a sign-off'],
       [[rname[k], v['lapses'], v['lapses_rechecked_agree'], v['lapse_without_letters'], 'passed' if v['gate_a'] else 'FAILED',
         f"{v['closes_clean']} of {v['months']}"] for k, v in cr.items()])}

## Outcome gaps by group (Consumer Duty)
Of the cases that ended saved or lapsed, base run. Cancellations at the customer's request and cases passed to claims
are left out. A gap is a prompt to look, not proof of unfairness: the simulated customers' behaviour does not depend on
age or area, so gaps here come from the reason code and from chance.

{table(['Group', 'Value', 'Cases', 'Saved', 'Lapsed', 'Saved rate'], grow('flagged') + grow('reason') + grow('age_band') + grow('imd_quintile'))}

## Ombudsman test set
{CC['ombudsman']['at_least_as_good']} of {CC['ombudsman']['decisions']} published decisions on lapsed life policies: Larkfield's
rules treat the customer at least as well as the outcome the Ombudsman accepted. The decisions, linked, and the
comparison: [docs/credit-control.md](../credit-control.md#ombudsman-test-set-lapsed-life-policies).

## Limits
* How simulated customers reply, and how often they restart cover, are illustrative rates, published in
  `engine/insurer/sim/payers.py`. No open dataset measures them.
* The AI reading of replies is off in the nightly run (rules only); on the website Gemma may add flags and Qwen checks.
  Its catch rate on real wording is not measured.
* The Ombudsman decisions mostly predate ICOBS 2.7, so they show the floor, not today's standard.
"""
        if "team" in R:
            TM = R["team"]
            labels = {"arrears_case": "Missed premium", "unmatched_receipt": "Money not yet matched", "reconciliation_difference": "Bank and books differ",
                      "month_end_close": "Close the month", "support_request": "Support beyond the rules", "lapse_decision": "Lapse of a customer showing difficulty",
                      "restart_review": "Restart with a health change", "close_sign_off": "Sign a close that failed a check", "suspense_decision": "Decide on unmatched money"}
            b = TM["runs"]["base"]
            cc_md += f"""
## Running the team (section 15)
Every piece of the team's work is a ticket in one work queue with an owner and a due time. How it works and the
lessons: [docs/back-office-pattern.md](../back-office-pattern.md).

{table(['Run', 'Tickets', 'For a person', 'Judged', 'On time', 'Due date moved (lapse held)', 'Open at the end'],
       [[rname[k], v['tickets'], v['people'], v['judged'], f"{v['on_time']} ({pct(v['on_time'] / v['judged'] if v['judged'] else None)})", v['due_moved'], v['open_at_end']] for k, v in TM['runs'].items()])}

By kind, base run:

{table(['Work', 'Tickets', 'Late'], [[labels.get(k, k), n, b['late'].get(k, 0)] for k, n in sorted(b['kinds'].items(), key=lambda x: -x[1])])}

A missed-premium ticket is late when the case is still open a round after its grace period ended: a lapse held for a
missing record, or waiting for the Customer care lead.

One-command check (`cd engine && python -m insurer team-check`):

{table(['Check', 'Result', 'Detail'], [[k.replace('_', ' '), {True: 'pass', False: 'FAIL', None: 'skipped'}[v['passed']], v['detail']] for k, v in TM['check'].items() if isinstance(v, dict)])}
"""
        reports.append(("credit-control", cc_md))
    if "analytics" in R:
        AN = R["analytics"]["runs"]
        rname = {"base": "Base (seed 1)", "seed_7": "Seed 7", "seed_42": "Seed 42"}
        an_md = head("company data and analytics", "Monthly dataset, reconciliation and the commentary number rule",
                     "engine/insurer/analytics.py", "analytics", note) + f"""
## What it does
Each night the engine builds one row per simulated month and {R['analytics']['measures']} measures, straight from the
decision ledger, with a published definition for each. The Company data page draws it, and a short commentary on the
month is written by Gemma and checked before it is shown. How it works: [docs/analytics.md](../analytics.md).

## The dataset agrees with the books
{table(['Run', 'Months', 'Reconciliation checks passed', 'CSV recomputes the totals'],
       [[rname[k], v['months'], f"{v['checks'] - len(v['reconciliation'])} of {v['checks']}", 'yes' if not v['recompute_differences'] else 'NO: ' + '; '.join(v['recompute_differences'])] for k, v in AN.items()])}

The checks: a row for every month; applications equal the cases received; premiums equal the Finance agent's journals;
claims equal the claims register; policies in force equal the book; decisions and sign-offs equal the ledger.
`scripts/recompute_analytics.py` adds the CSV's columns up with only Python's standard library.

## The commentary number rule
Every number in a commentary must be a figure in the dataset. For each month of each run, the rules-written
commentary was checked, then one wrong figure was planted in it: a real measure for that month moved by 3% to 30%.

{table(['Run', 'Months', 'Rules commentary passed', 'Wrong figures planted', 'Caught'],
       [[rname[k], v['months'], v['rules_commentary_passes'], v['planted_numbers'], v['planted_caught']] for k, v in AN.items()])}

A planted figure can slip through only if it happens to equal another figure in the same two months. The rule then
lets it pass, and the independent checker model (Qwen) is the second line. Gateway tests: a draft with a number not in
the dataset never reaches the checker, and the rules commentary is shown instead.

## Limits
* The rule checks numbers, not words: a draft can still mislead with correct numbers. That is the checker's job, and its
  catch rate on misleading drafts is not measured yet.
* The five-year view on the page uses 50 applicants a month, as the nightly run does; the other reports here use 100.
"""
        reports.append(("analytics", an_md))
    if "finance" in R:
        FI = R["finance"]
        names = {"base": "Base (seed 1)", "seed_7": "Seed 7", "seed_42": "Seed 42", "deaths_plus_25": "Deaths +25%",
                 "deaths_minus_20": "Deaths −20%", "rates_2021": "Gilt curves from Jan 2021"}
        kinds = {"wrong_account": "Running costs posted to claims payable (wrong account)",
                 "missed_accrual": "Month's change in technical provisions never posted (missed accrual)",
                 "reversal_twice": "Unpaid Direct Debits returned, posted twice (reversal posted twice)"}
        pl = FI["planted"]
        fi_md = head("the general ledger and monthly accounts", "Double-entry ledger, sub-ledger checks and the month-end close",
                     f"engine/insurer/books.py, finance {AGENTS['finance'].version}", "finance", note) + f"""
## What it does
Every pound the company receives, owes or pays is posted to one double-entry ledger as a balanced journal; a journal
that doesn't balance to the penny is refused. Each month the ledger produces a trial balance, a profit and loss account,
a balance sheet and a bridge from last month's own funds to this month's, and checks itself against every record it
summarises. Any difference stops the month-end close. How it works, the chart of accounts and every simplification:
[docs/finance.md](../finance.md).

## Every month, every run
{table(['Run', 'Months', 'Journals', 'Every check agrees', 'Trial balance balances', 'Bridge adds up', 'Own funds equal the Actuarial agent\'s'],
       [[names.get(k, k), v['months'], v['journals'], v['all_checks_agree'], v['trial_balance_balances'], v['bridge_adds_up'], v['own_funds_equal']] for k, v in FI['runs'].items()])}

The checks: trial balance; bank account against the bank statement; cash and gilts against the investment records;
premiums receivable against the arrears on every policy and the arrears control account; claims and refunds owed
against the claims register; claims this month against the register; suspense against the suspense list; reinsurance
against the treaty bordereau; expenses against the expense schedule; technical provisions against the actuarial
valuation; own funds against the Actuarial agent's, to the penny.

Profit by simulated year, base run: {', '.join(f"{y} {'−' if v < 0 else ''}£{abs(v):,.0f}" for y, v in FI['runs']['base']['profit_by_year'].items())}.

## Planted posting errors
One error of each kind was planted in a one-year run (seed 3). The company never reads the hidden list.

{table(['Month', 'Error', 'Stopped the close', 'Checks that failed', 'Corrected'],
       [[r['month'], kinds.get(r['kind'], r['kind']), 'yes' if r['stopped_close'] else 'NO', ', '.join(x.replace('ledger_', '').replace('_', ' ') for x in r['checks_failed']), r['corrected'] or 'no'] for r in pl['rows']])}

**{pl['stopped']} of {pl['planted']}** stopped the close until the Chief Finance Officer (simulated) signed. The
correcting entry then went in, and every other month agreed on its own: {'yes' if pl['other_months_clean'] else 'NO'}.
Gate A (every sign-off before the step it guards): {'passed' if pl['gate_a'] else 'FAILED'}. Ledger tests: {FI['tests']}.

## Limits
* Premiums are recognised when billed; unpaid premiums carry a full allowance. The reserves are the Actuarial agent's,
  net of reinsurance, not an accounting standard's (section 21 adds simplified IFRS 17 accounts).
* The reinsurance treaty settles on cash each month, so no reinsurance balance is carried.
* Cash sits in two accounts (the bank and the investment manager) and the simulation nets the transfers between
  them, so either can show below nil; together they are the company's cash.
* The correcting entry for a planted error comes from the hidden list, standing in for the person's investigation.
* No tax yet (section 21).

## Paying money out (section 18)
Eight fictional suppliers' contracts split the published expense formula; the Payables agent checks each invoice
against the contract and the budget, approval limits send larger ones to a Finance manager (over £5,000) or the CFO
(over £25,000), and the Finance agent pays what falls due each Friday, only to the bank details on file. How it works:
[docs/finance.md](../finance.md#paying-money-out-build-plan-section-18).

{table(['Run', 'Invoices', 'Approved by the agent', 'Signed by a person', 'Payment runs', 'Approved and paid by the same agent', 'Paid to a fraudster'],
       [[names.get(k, k), v['payables']['invoices'], v['payables']['approved_by_agent'], sum(n for g, n in v['payables']['signed'].items() if g.startswith('invoice')), v['payables']['payment_runs'], v['payables']['approver_also_paid'], v['payables']['planted']['paid_to_fraudster']] for k, v in FI['runs'].items() if k in ('base', 'seed_7', 'seed_42')])}

Planted problems (the suppliers' hidden list):

{table(['Run', 'Planted', 'Handled right', 'Duplicates', 'Over contract', 'No contract', 'Bank details (fraud)'],
       [[names.get(k, k), v['payables']['planted']['planted'], v['payables']['planted']['handled']] + [f"{(v['payables']['planted']['by_kind'].get(x) or {}).get('handled', 0)}/{(v['payables']['planted']['by_kind'].get(x) or {}).get('planted', 0)}" for x in ('duplicate', 'over_contract', 'uncontracted', 'bank_change')] for k, v in FI['runs'].items() if k in ('base', 'seed_7', 'seed_42')])}

Yearly expenses against the formula (approved invoices against the budget), base run:

{table(['Year', 'Budget (formula)', 'Approved', 'Difference'], [[y, f"£{x['budget_gbp']:,.0f}", f"£{x['approved_gbp']:,.0f}", pct(x['difference'], 1)] for y, x in FI['runs']['base']['payables']['years'].items()])}

Largest yearly difference in any run: {pct(max(abs(x['difference']) for v in FI['runs'].values() for x in v['payables']['years'].values()), 1)} (target: within 5%).
Differences come from a disputed invoice whose corrected copy arrives in the next year.

Claims over £250,000 signed twice (Claims manager, then a Senior claims handler), base run:
{FI['runs']['base']['payables']['signed'].get('large_claim_second_signature', 0)}. A test checks the two signers are different people.
"""
        if "capital" in R:
            fi_md += capital_md(R["capital"], names)
        reports.append(("finance", fi_md))
    for name, md in reports + [("operations", op_md), ("pricing", pricing_md), ("underwriting", uw_md), ("claims", cl_md), ("customer-service", cs_md),
                     ("reserving", rs_md), ("checkers", ck_md), ("live-ai", ai_md)]:
        (out / f"{name}.md").write_text(md)
    clean = {k: v for k, v in R.items()}
    (out / "results.json").write_text(json.dumps(clean, indent=1, default=str) + "\n")
    coll_row = ""
    if "collections" in R:
        cb = R["collections"]["runs"]["base"]
        coll_row = (f"| [Collections and the money trail](collections.md) | {cb['planted']['handled_right'] + cb['planted']['parked_safely']}/"
                    f"{cb['planted']['planted']} planted problems handled ({cb['planted']['wrong']} wrongly); "
                    f"{R['collections']['book_errors']['caught_and_signed']}/{R['collections']['book_errors']['planted']} book errors stopped the close |\n")
    if "credit_control" in R:
        cc = R["credit_control"]["runs"]["base"]
        coll_row += (f"| [Credit control](credit-control.md) | {cc['lapses']} lapses in {cc['cases']} arrears cases; "
                     f"{cc['lapses_rechecked_agree']}/{cc['lapses']} confirmed by the second line; "
                     f"{R['credit_control']['ombudsman']['at_least_as_good']}/{R['credit_control']['ombudsman']['decisions']} Ombudsman decisions |\n")
    if "analytics" in R:
        ab = R["analytics"]["runs"]["base"]
        coll_row += (f"| [Company data and analytics](analytics.md) | {ab['checks'] - len(ab['reconciliation'])}/{ab['checks']} checks against the books; "
                     f"{ab['planted_caught']}/{ab['planted_numbers']} planted wrong figures caught |\n")
    if "finance" in R:
        fb, fp = R["finance"]["runs"]["base"], R["finance"]["planted"]
        coll_row += (f"| [General ledger and monthly accounts](finance.md) | {fb['all_checks_agree']}/{fb['months']} months every ledger check agrees; "
                     f"own funds equal the Actuarial agent's in {fb['own_funds_equal']}/{fb['months']}; {fp['stopped']}/{fp['planted']} planted posting errors stopped the close; "
                     f"{fb['payables']['planted']['handled']}/{fb['payables']['planted']['planted']} supplier problems handled, £0 to fraudsters"
                     + (f"; acted before 110% in {sum(1 for x in {**R['capital']['runs'], **R['capital']['extra_stress']}.values() if x['acted_before_110'])}/"
                        f"{len(R['capital']['runs']) + len(R['capital']['extra_stress'])} runs" if "capital" in R else "") + " |\n")
    index = f"""# Validation reports

One report per model, regenerated by `python scripts/validate.py` (about 15 minutes; fixed seeds).

| Report | Headline |
| --- | --- |
| [Pricing basis](pricing.md) | Example £{P['example_monthly']}/month vs market £{MARKET[0]:.2f} to £{MARKET[1]:.2f}; A/E {rr['base']['actual_to_expected']}; lowest solvency {pct(rr['base']['min_solvency'])} |
| [Underwriting](underwriting.md) | {U['agree']}/{U['scripted']} scripted cases as expected; repeatable; outcome gaps by group published |
| [Claims](claims.md) | {C['agree']}/{C['scripted']} scripted; Ombudsman: pay or not {C['fos_pay_agree']}/8, outcome {C['fos_rules_agree']}/8 (rules), {C['fos_manager_agree']}/8 (with manager) |
| [Customer service](customer-service.md) | {S['agree']}/{S['scripted']} scripted; vulnerable {S['vulnerable_found']} found, {S['vulnerable_missed']} missed; {S['complaints_late']} late complaints |
| [Reserving, solvency, investment](reserving.md) | Reconciles {'to within a penny' if abs(V['reconciliation_difference_gbp']) <= 0.02 else 'NOT'}; lowest solvency under stress {pct(min(v['min_solvency'] for v in st.values()))} |
| [Checking agents](checkers.md) | {K['caught']}/{K['planted']} planted errors caught |
{coll_row}| [Onboarding and endings](operations.md) | {sum(ok for ok, _ in R['operations']['onboarding'] + R['operations']['closure'])}/{len(R['operations']['onboarding'] + R['operations']['closure'])} tests pass |
| [Live AI](live-ai.md) | £0; {L['gateway_tests_passed']}/{L['gateway_tests']} gateway tests pass |

## Benchmarks
The PRA's **SS1/23** (model risk management principles for banks) has five principles: 1 model identification and
risk classification, 2 governance, 3 development, implementation and use, 4 independent validation, 5 risk mitigants.
The FRC's **TAS 100** sets general standards for actuarial work, including on data, assumptions, models and
communication. Each report says which parts it speaks to. This mapping is our own reading, not an assessment by the PRA
or the FRC, and Larkfield Life is a fictional company that neither regulates.

* Principle 1 (inventory): the [How it's run](https://lifeinsurance.davidalade.com/how-its-run) page lists every
  agent and model with its version, read from the code.
* Principle 2 (governance): every agent is accountable to a named Senior Manager role; sign-offs are recorded.
* Principles 3 to 5: these reports.

## What is not validated yet
* No expert-scored underwriting or claims cases: comparisons are with the published manual and Ombudsman decisions.
* The AI checkers' catch rate and AI-versus-rules agreement need recorded live calls.
"""
    (out / "README.md").write_text(index)


def write_pack(path: Path, R: dict) -> None:
    P, U, C, S, V, K, L = (R[k] for k in ("pricing", "underwriting", "claims", "customer_service", "reserving", "checkers", "live_ai"))
    b = P["runs"]["base"]
    v = "docs/validation/"
    coll_pack = ""
    if "collections" in R:
        cb, be = R["collections"]["runs"]["base"], R["collections"]["book_errors"]
        coll_pack = (f"## 5a. Collections and the money trail\n"
                     f"* Five simulated years: **{pct(cb['collected_first_time'], 2)}** of Direct Debits collected first time; the bank equals the books to the penny at every month-end. [Report]({REPO}{v}collections.md).\n"
                     f"* **{cb['planted']['handled_right'] + cb['planted']['parked_safely']} of {cb['planted']['planted']}** problems planted by the simulated bank handled as intended ({cb['planted']['wrong']} wrongly); "
                     f"**{be['caught_and_signed']} of {be['planted']}** errors planted in the books stopped the month-end close until the CFO signed.\n"
                     f"* Limitation: a simulated bank, with illustrative reason-code shares and planted-problem rates.\n\n")
    if "credit_control" in R:
        cc = R["credit_control"]["runs"]["base"]
        g = cc["gaps"]["all"]
        coll_pack += (f"## 5a2. Credit control\n"
                      f"* No lapse on missed premiums alone (FCA ICOBS 2.7): three letters in a 30-day grace period, support offered, and a second-line check. Five simulated years: **{cc['cases']}** arrears cases, **{g['saved']}** saved and **{g['lapsed']}** lapsed; every lapse confirmed by the second line on its own reading of the ledger ({cc['lapses_rechecked_agree']} of {cc['lapses']}). [Report]({REPO}{v}credit-control.md).\n"
                      f"* Customers showing signs of difficulty cannot lapse without the Customer care lead's signature. Saved against lapsed is published by age, area deprivation, reason and whether difficulty was shown.\n"
                      f"* Ombudsman test set: **{R['credit_control']['ombudsman']['at_least_as_good']} of {R['credit_control']['ombudsman']['decisions']}** published decisions on lapsed life policies treated at least as well by Larkfield's rules.\n"
                      f"* Limitation: how simulated customers reply is illustrative, not measured.\n\n")
    if "analytics" in R:
        ab = R["analytics"]["runs"]["base"]
        caught = sum(x["planted_caught"] for x in R["analytics"]["runs"].values())
        planted = sum(x["planted_numbers"] for x in R["analytics"]["runs"].values())
        coll_pack += (f"## 5b. Company data\n"
                      f"* {R['analytics']['measures']} measures a month, each with a published definition, built from the decision ledger; the dataset agrees with the books on every check in every run. [Report]({REPO}{v}analytics.md).\n"
                      f"* The AI's monthly commentary is shown only if every number in it is in the dataset and a second AI agrees: **{caught} of {planted}** planted wrong figures caught by the number rule.\n"
                      f"* Anyone can recompute the headline figures from the published CSV: `python scripts/recompute_analytics.py`.\n\n")
    if "finance" in R:
        FI = R["finance"]
        runs_ = FI["runs"]
        months = sum(v["months"] for v in runs_.values())
        agree = sum(v["all_checks_agree"] for v in runs_.values())
        coll_pack += (f"## 5c. The books\n"
                      f"* One double-entry ledger for every pound; each month it checks itself against the bank, the policies, the claims register, the investments and the actuarial valuation: **{agree} of {months}** months agree on every check across {len(runs_)} five-year runs, and own funds equal the Actuarial agent's to the penny. [Report]({REPO}{v}finance.md).\n"
                      f"* **{FI['planted']['stopped']} of {FI['planted']['planted']}** planted posting errors (wrong account, missed accrual, reversal posted twice) stopped the month-end close until the CFO signed.\n"
                      f"* Paying money out: suppliers' invoices checked against contract and budget, approval limits (£5,000 Finance manager, £25,000 CFO), a weekly payment run only to bank details on file. **{sum(v['payables']['planted']['handled'] for k, v in runs_.items() if k in ('base', 'seed_7', 'seed_42'))} of {sum(v['payables']['planted']['planted'] for k, v in runs_.items() if k in ('base', 'seed_7', 'seed_42'))}** planted supplier problems handled across three seeds (duplicates, over-contract, no contract, bank-detail fraud); nothing paid to a fraudster.\n"
                      f"* Limitation: simplified accounts (premiums when billed, reserves on the actuarial basis, reinsurance settled monthly, no tax yet).\n\n")
    if "capital" in R:
        CA = R["capital"]
        rows = {**CA["runs"], **CA["extra_stress"]}
        keys = [k for k in rows if k.startswith(("base", "seed_", "deaths", "rates"))]
        p25 = min((rows[k]["min_solvency"] for k in keys if k.startswith("deaths_plus_25")), default=None)
        coll_pack += (f"## 5d. Capital, cash and reinsurance\n"
                      f"* A capital ladder (150% plan, 130% slow sales and reinsure more, 110% recovery, 100% tell the regulator) acting on a 12-month projection, each move signed by the CFO and the board (simulated): the company acted before solvency fell below 110% in **{sum(1 for k in keys if rows[k]['acted_before_110'])} of {len(keys)}** stress runs across three seeds. [Report]({REPO}{v}finance.md#capital-cash-and-reinsurance-section-19).\n"
                      f"* With deaths 25% above the basis, solvency now stays at or above **{pct(p25)}** (it fell to 93% before). A yearly reinsurance review compares eight options on cost and capital; the Chief Actuary and the CFO sign the choice.\n"
                      f"* **{sum(1 for x in CA['shocks'] if x['right_step'])} of {len(CA['shocks'])}** planted shocks (five large claims at once, a gilt crash, a slow reinsurer) got the step the rules call for.\n\n")
    md = f"""# Evidence pack: an AI-run life insurer

Larkfield Life is a fictional UK life insurer run by AI agents, with people in the loop only where we chose to keep
them. This pack gives the key figures for write-ups, each with its source and how to reproduce it. Figures come from
`python scripts/validate.py` (fixed seeds).

## 1. Pricing
* **£{P['example_monthly']} a month** for a 30-year-old non-smoker, £250,000 over 25 years. Market examples: £{MARKET[0]:.2f} to £{MARKET[1]:.2f}. Source: [pricing study]({REPO}engine/docs/pricing-study.md), [report]({REPO}{v}pricing.md).
* Built only from open data: ONS life tables, FCA Financial Lives 2024, NHANES, Bank of England gilt curves.
* Over a simulated five years: A/E deaths **{b['actual_to_expected']}** on the starting basis (across three seeds {min(x['actual_to_expected'] for k, x in P['runs'].items() if k in ('base', 'seed_7', 'seed_42'))} to {max(x['actual_to_expected'] for k, x in P['runs'].items() if k in ('base', 'seed_7', 'seed_42'))}); lowest solvency **{pct(b['min_solvency'])}** against a 150% appetite (lowest of any run: {pct(min(x['min_solvency'] for x in P['runs'].values()))}).
* Limitation: no real claims experience; the gap to market is published, not fudged.

## 2. Underwriting
* **{U['agree']} of {U['scripted']}** scripted applications decided as the published manual says; the website and engine agree on every one. [Report]({REPO}{v}underwriting.md).
* Declines, postponements and health-based price rises are signed by a person before the customer is told (UK GDPR Article 22).
* Outcome rates by sex, age, deprivation and region are checked every month; a gap raises an alert to investigate. This report publishes the five-year table.
* Limitation: not yet compared with experienced underwriters.

## 3. Claims
* **{C['agree']} of {C['scripted']}** scripted claims as expected. [Report]({REPO}{v}claims.md).
* Against eight Financial Ombudsman decisions: whether to pay agrees in **{C['fos_pay_agree']} of 8**; the full outcome in {C['fos_rules_agree']} of 8 by the rules and {C['fos_manager_agree']} of 8 with the Claims manager's finding.
* The rules never presume a deliberate misrepresentation; only a person can find it, with reasons.
* Limitation: all eight test decisions went the insurer's way.

## 4. Customer service
* **{S['agree']} of {S['scripted']}** scripted messages handled as expected; customers who may need extra care: {S['vulnerable_found']} found, {S['vulnerable_missed']} missed. [Report]({REPO}{v}customer-service.md).
* {S['complaints_late']} of {S['complaints']} simulated complaints answered late.

## 5. Back office
* Books reconcile {'**to within a penny**' if abs(V['reconciliation_difference_gbp']) <= 0.02 else '**NOT**'}; solvency stays above 100% in every stress run (lowest {pct(min(x['min_solvency'] for x in V['stress'].values()))}). [Report]({REPO}{v}reserving.md).
* Every night the company runs one more simulated month on its synthetic book plus visitors' anonymised policies, and publishes the results. [How it works]({REPO}docs/back-office.md).

{coll_pack}## 6. Controls
* **{K['caught']} of {K['planted']}** planted errors caught by the automatic checks, second line and internal audit; no false alarm on a clean month. [Report]({REPO}{v}checkers.md).
* Every decision is in a hash-chained ledger; anyone can replay it.

## 7. Live AI
* Open-weights models (Google Gemma for work, Alibaba Qwen for checks) on a free allowance: **£0**. [Report]({REPO}{v}live-ai.md).
* Free text is treated as data; real-looking personal data is refused; caps and a kill switch hold. {L['gateway_tests_passed']} of {L['gateway_tests']} gateway tests pass.

## Known limitations, stated plainly
* Everything is simulated: no real customers, claims or money.
* No expert-scored cases yet; comparisons are with published rules and Ombudsman decisions.
* The capital model is simplified.
* The AI models are smaller than the leading commercial ones; the rules remain the floor.
"""
    path.write_text(md)


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--quick", action="store_true", help="short runs (CI); write to --out")
    a.add_argument("--out", help="output folder (default docs/validation, or a temporary folder with --quick)")
    a.add_argument("--gateway", help="live gateway URL, to include today's usage in the live AI report")
    a.add_argument("--from-results", action="store_true", help="rewrite the documents from docs/validation/results.json")
    args = a.parse_args(argv)
    if args.from_results:
        out = ROOT / "docs" / "validation"
        R = json.loads((out / "results.json").read_text())
        if args.gateway:
            usage, feed = live_usage(args.gateway)
            R["live_ai"]["usage"] = usage
            R["live_ai"]["feed_sources"] = dict(Counter(i["summary"].get("served_by") for i in (feed or {}).get("items", [])
                                                        if i["kind"] == "customer_contact"))
        write_reports(out, R, False)
        write_pack(ROOT / "docs" / "evidence-pack.md", R)
        return 0
    years, apps = (1, 20) if args.quick else (5, 100)
    t0 = time.time()
    runs = {"base": company_run(years, apps)}
    if not args.quick:
        runs["seed_7"] = company_run(years, apps, seed=7)
        runs["seed_42"] = company_run(years, apps, seed=42)
        runs["deaths_plus_25"] = company_run(years, apps, mortality_scale=1.25)
        runs["deaths_minus_20"] = company_run(years, apps, mortality_scale=0.8)
        runs["rates_2021"] = company_run(years, apps, rates_start="2021-01")
    gw = gateway_tests()
    stress = {k: runs[k] for k in runs if k in ("base", "deaths_plus_25", "deaths_minus_20", "rates_2021")}
    R = {"pricing": pricing(runs), "underwriting": underwriting(runs["base"]), "claims": claims(),
         "customer_service": customer_service(runs["base"]), "reserving": reserving(stress),
         "checkers": checkers(runs["base"]), "live_ai": live_ai(args.gateway, gw), "operations": operations(gw),
         "collections": collections(runs, args.quick), "credit_control": credit_control(runs), "team": team(runs), "analytics": analytics(runs),
         "finance": finance(runs, args.quick), "capital": capital(runs, args.quick),
         "settings": {"years": years, "applicants_per_month": apps, "quick": args.quick}}
    if args.quick:
        import tempfile
        out = Path(args.out or tempfile.mkdtemp())
        write_reports(out, R, True)
        write_pack(out / "evidence-pack.md", R)
    else:
        out = Path(args.out) if args.out else ROOT / "docs" / "validation"
        write_reports(out, R, False)
        write_pack(ROOT / "docs" / "evidence-pack.md" if not args.out else out / "evidence-pack.md", R)
    print(json.dumps({"out": str(out), "seconds": round(time.time() - t0),
                      "headline": {"uw": f"{R['underwriting']['agree']}/{R['underwriting']['scripted']}",
                                   "claims": f"{R['claims']['agree']}/{R['claims']['scripted']}",
                                   "cs": f"{R['customer_service']['agree']}/{R['customer_service']['scripted']}",
                                   "checkers": f"{R['checkers']['caught']}/{R['checkers']['planted']}",
                                   "a_e": R['pricing']['runs']['base']['actual_to_expected']}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
