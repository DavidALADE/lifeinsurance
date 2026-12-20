"""Credit control (build plan section 14): what happens after a premium is missed.

Each simulated month, after the collection run and the bank reconciliation and before the month's journal:

1. Cases whose 30-day grace period has ended are looked at again. Paid up: closed, the policy saved. Paying again
   but still owing: what's owed is spread over the next premiums. Otherwise the Credit Control Agent checks the
   record. A policy lapses only if every letter was sent, support was offered, nothing was agreed and no sign of
   difficulty is open; the second line (Risk and Compliance) re-reads the ledger and must agree. With a sign of
   difficulty open, the Customer care lead signs first.
2. Each premium missed this month opens an arrears case. The agent acts on the bank's reason code (collect once
   more, ask about a cancelled instruction, ask for new bank details, or pass to claims) and sends letters on day 1,
   7 and 21. Cover carries on.
3. Customers who reply (simulated in sim/payers.py) are read by the agent: signs of difficulty are flagged and the
   support they ask for is agreed by the rules, or by a Credit control manager when it goes beyond them.
4. Customers whose policy lapsed can restart it within 6 months by paying what's owed (a short health declaration
   from 3 months).

Payment holidays: the Collections Agent skips the policy for the agreed months; cover carries on; what was missed
is collected over the following 12 months with the premium. Nothing is ever charged as a fee.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .agents.credit_control import add_days, months_between
from .money import collection_date, gl, received_for_arrears
from .sim.bank import reference

SAVED = ("paid_up", "arrangement", "represented")


def MONEY_FIELDS() -> dict[str, Any]:
    """Section 14 fields on every policy: missed premiums being repaid, and payment holidays."""
    return {"deferred_gbp": 0.0, "instalment_gbp": 0.0, "instalments_left": 0, "holiday_left": 0,
            "last_holiday_start": None}


@dataclass
class CreditDesk:
    behaviour: Any = None  # sim/payers.PayerBehaviour, or None (scripted cases, the website)
    cases: dict[str, dict[str, Any]] = field(default_factory=dict)  # open arrears case per policy
    closed: list[dict[str, Any]] = field(default_factory=list)
    lapsed: dict[str, dict[str, Any]] = field(default_factory=dict)  # policy -> what's needed to restart it
    months: list[dict[str, Any]] = field(default_factory=list)
    pending_money: dict[str, float] = field(default_factory=dict)
    count: int = 0
    _tally: Counter = field(default_factory=Counter)

    def all_cases(self) -> list[dict[str, Any]]:
        return self.closed + list(self.cases.values())


# ---- small helpers ---------------------------------------------------------------------------------------------

def _event(company, pid: str, event: str, case: dict | None, **payload) -> None:
    company.ledger.append(case_id=pid, actor="credit_control", actor_type="system", event=event,
                          payload={**({"arrears_case": case["case_id"]} if case else {}), **payload})


def _close(company, case: dict, outcome: str) -> None:
    desk: CreditDesk = company.credit
    if getattr(company, "queue", None) is not None:
        company.queue.close(case["case_id"], company.today, outcome)
    case.update(status="closed", outcome=outcome, closed=company.today)
    desk.cases.pop(case["policy_id"], None)
    desk.closed.append(case)
    desk._tally[f"closed_{outcome}"] += 1
    _event(company, case["policy_id"], "credit.closed", case, outcome=outcome)


def _view(case: dict) -> dict:
    keys = ("policy_id", "code", "mandate", "due", "amount", "route", "grace_ends", "contacts", "offers", "flags",
            "arrangement", "support_pending")
    return {k: case.get(k) for k in keys}


def _send(company, case: dict, contact: dict) -> None:
    case["contacts"].append({"day": contact["day"], "date": contact["date"], "letter": contact["letter"]})
    company.credit._tally["letters"] += 1
    _event(company, case["policy_id"], "credit.letter", case, day=contact["day"], date=contact["date"],
           letter=contact["letter"], text=contact["text"])


def flag(company, pid: str, flags, source: str) -> None:
    """Add signs of difficulty to an open case (from a reply, or from any message the customer sends)."""
    case = company.credit.cases.get(pid) if company.credit else None
    new = sorted(set(flags) - set(case["flags"])) if case else []
    if not new:
        return
    case["flags"] = sorted(set(case["flags"]) | set(new))
    company.credit._tally["flagged"] += 1
    _event(company, pid, "credit.flag", case, flags=new, source=source)


def _policy_view(p: dict) -> dict:
    return {"premium": p["monthly_premium_gbp"], "arrears_gbp": p["arrears_gbp"], "deferred_gbp": p["deferred_gbp"],
            "sum_assured": p["sum_assured"], "term_years": p["term_years"]}


def apply_terms(company, pid: str, terms: dict) -> None:
    """Put agreed support into effect: what's owed moves from arrears to an instalment plan (no cash moves)."""
    p = company.policies[pid]
    if p["arrears_gbp"]:
        gl(company, company.today, f"Unpaid premiums moved into a support plan: {pid}",
           [("4030", p["arrears_gbp"]), ("1300", -p["arrears_gbp"])], "credit_control.support", "support_plan", pid)
        company.money.arrears_control = round(company.money.arrears_control - p["arrears_gbp"], 2)
        p["arrears_gbp"], p["unpaid_refs"] = 0.0, []
    p["deferred_gbp"] = round(terms.get("deferred_gbp", 0.0), 2)
    p["instalments_left"] = terms.get("repay_months", 0) if p["deferred_gbp"] else 0
    p["instalment_gbp"] = terms.get("instalment_gbp", 0.0) if p["deferred_gbp"] else 0.0
    opt = terms["option"]
    if opt == "payment_holiday":
        p["holiday_left"], p["last_holiday_start"] = terms["months"], company.today
    if opt == "new_mandate":
        p["mandate"] = "active"
        company.money.bank.new_mandate(pid)
    if opt in ("reduce_cover", "shorter_term"):
        old = {k: p[k] for k in ("sum_assured", "term_years", "monthly_premium_gbp")}
        p["monthly_premium_gbp"] = terms["new_premium"]
        if opt == "reduce_cover":
            p["sum_assured"] = terms["new_sum_assured"]
        else:
            p["term_years"] = terms["new_term_years"]
            s = date.fromisoformat(p["start_date"])
            p["end_date"] = date(s.year + p["term_years"], s.month, min(s.day, 28)).isoformat()
        company.ledger.append(case_id=pid, actor="orchestrator", actor_type="system", event="policy.changed",
                              payload={"why": f"credit control: {opt}", "before": old,
                                       "after": {k: p[k] for k in old}, "health_questions": False})
    company.credit._tally[f"support_{opt}"] += 1


def _ask_support(company, case: dict, option: str, months: int | None = None) -> None:
    pid = case["policy_id"]
    p = company.policies[pid]
    inputs = {"task": "support", "option": option, "policy": _policy_view(p),
              "last_holiday_start": p["last_holiday_start"]}
    if months is not None:
        inputs["months"] = months
    res = company.orchestrator.run_agent(pid, "credit_control", inputs=inputs)
    out = res.output
    if out["granted"] is True:
        apply_terms(company, pid, out["terms"])
        _event(company, pid, "credit.support", case, granted=True, terms=out["terms"], text=out["text"])
        case["arrangement"] = out["terms"]
        _close(company, case, "arrangement")
    else:
        case["support_pending"] = out["terms"]
        r = company._open_review("credit_control_exception", pid, "credit_control",
                                 {"arrears_case": case["case_id"], "terms": out["terms"], "proposal": "agree"})
        case["review_id"] = r.review_id
        _event(company, pid, "credit.support_referred", case, terms=out["terms"], review_id=r.review_id)


def decide_exception(company, review, reviewer: str, approve: bool) -> None:
    """A Credit control manager decides support beyond the rules. The agent never refuses; a person may."""
    pid = review.subject_id
    case = company.credit.cases.get(pid)
    if case is None or case.get("review_id") != review.review_id:
        return
    terms = case.pop("support_pending")
    case["review_id"] = None
    if approve:
        apply_terms(company, pid, terms)
        _event(company, pid, "credit.support", case, granted=True, terms=terms, signed_by=reviewer)
        case["arrangement"] = terms
        _close(company, case, "arrangement")
    else:  # the person offers the published support instead: up to 3 months
        months = min(terms.get("months", 3), 3)
        _event(company, pid, "credit.support_declined", case, terms=terms, signed_by=reviewer)
        if terms["option"] == "payment_holiday" and months:
            fallback = dict(terms, months=months)
            apply_terms(company, pid, fallback)
            _event(company, pid, "credit.support", case, granted=True, terms=fallback, signed_by=reviewer)
            case["arrangement"] = fallback
            _close(company, case, "arrangement")


# ---- lapse -----------------------------------------------------------------------------------------------------

def _second_line(company, pid: str, case: dict) -> dict:
    entries = [e for e in company.ledger if e["case_id"] == pid]
    return company.orchestrator.run_agent(pid, "risk_compliance", inputs={
        "task": "check_lapse", "entries": entries, "policy_id": pid, "arrears_case": case["case_id"]}).output


def _lapse(company, case: dict, signed_by: str | None = None) -> bool:
    """Record the lapse after the second line agrees. Returns True if it lapsed."""
    pid = case["policy_id"]
    chk = _second_line(company, pid, case)
    if not chk["agrees"]:
        company.credit._tally["lapse_check_disagreed"] += 1
        case["grace_ends"] = add_days(company.today, 30)  # put right what's missing first
        if company.queue is not None:
            company.queue.move_due(case["case_id"], case["grace_ends"])
        return False
    p = company.policies[pid]
    owed = round(p["arrears_gbp"] + p["deferred_gbp"], 2)
    _event(company, pid, "credit.lapsed", case, owed_gbp=owed, signed_by=signed_by, letter="CC_LAPSED")
    company.credit.lapsed[pid] = {"lapsed_on": company.today, "owed_gbp": owed, "premium": p["monthly_premium_gbp"],
                                  "arrears_case": case["case_id"], "status": "lapsed"}
    _close(company, case, "lapsed")
    return True


def sign_lapse(company, review, reviewer: str, approve: bool) -> None:
    """The Customer care lead signs (or stops) the lapse of a customer showing signs of difficulty."""
    pid = review.subject_id
    case = company.credit.cases.get(pid)
    if case is None or case.get("review_id") != review.review_id:
        return
    case["review_id"] = None
    p = company.policies[pid]
    if approve and p["status"] == "in_force" and p["arrears_gbp"] > 0:
        if _lapse(company, case, signed_by=reviewer):
            company._set_policy_status(pid, "lapsed", "grace period ended: premiums unpaid after letters and support "
                                                       "(credit control, signed by the Customer care lead)")
    else:  # keep helping: another month of grace and letters
        case["grace_ends"] = add_days(company.today, 30)
        if company.queue is not None:
            company.queue.move_due(case["case_id"], case["grace_ends"])
        case["contacts"] = []
        case["reopened"] = case.get("reopened", 0) + 1


# ---- reinstatement ---------------------------------------------------------------------------------------------

def _reinstate_now(company, pid: str, owed: float, signed_by: str | None = None) -> None:
    mt = company.money
    p = company.policies[pid]
    ref = f"REINSTATE-{pid}"
    mt.book(company.today, "receipt", owed, ref, policy_id=pid)
    mt.bank.receive(company.today, owed, ref, "receipt")
    gl(company, company.today, f"Premiums paid to reinstate {pid}", [("1000", owed), ("4000", -owed)],
       "credit_control.reinstatement", "reinstatement", ref)
    desk: CreditDesk = company.credit
    desk.pending_money["reinstatement_received_gbp"] = round(desk.pending_money.get("reinstatement_received_gbp", 0.0) + owed, 2)
    p.update(status="in_force", mandate="active", missed=0, deferred_gbp=0.0, instalments_left=0, instalment_gbp=0.0)
    mt.bank.new_mandate(pid)
    mt.bank.episodes[pid] = 0
    desk.lapsed[pid]["status"] = "reinstated"
    desk._tally["reinstated"] += 1
    _event(company, pid, "credit.reinstated", None, owed_gbp=owed, signed_by=signed_by, letter="CC_REINSTATED")
    company._set_policy_status(pid, "in_force", "reinstated: what was owed was paid within 6 months")


def reinstate(company, pid: str, declaration: str | None = None) -> dict:
    """The customer asks to restart a lapsed policy and pays what's owed."""
    desk: CreditDesk = company.credit
    rec = desk.lapsed[pid]
    owed = round(rec["owed_gbp"] + rec["premium"] * months_between(rec["lapsed_on"], company.today), 2)
    res = company.orchestrator.run_agent(pid, "credit_control", inputs={
        "task": "reinstate", "lapsed_on": rec["lapsed_on"], "owed_gbp": owed, "health_declaration": declaration})
    out = res.output
    if out["decision"] == "reinstate":
        _reinstate_now(company, pid, owed)
    elif out["decision"] == "refer_underwriter":
        r = company._open_review("health_based_adverse_decision", pid, "credit_control",
                                 {"reinstatement": pid, "owed_gbp": owed,
                                  "proposal": "not restarted: health has changed; a new application is needed"})
        rec.update(status="referred", review_id=r.review_id, owed_now=owed)
    elif out["decision"] == "too_late":
        rec["status"] = "too_late"
    return out


def decide_reinstatement(company, review, reviewer: str, approve: bool) -> None:
    """An underwriter decides a 3-6 month restart where health changed. Approve = agree it can't restart."""
    pid = review.subject_id
    rec = company.credit.lapsed.get(pid)
    if rec is None or rec.get("review_id") != review.review_id:
        return
    if approve:
        rec["status"] = "refused"
        _event(company, pid, "credit.reinstatement_refused", None, signed_by=reviewer)
    else:
        _reinstate_now(company, pid, rec["owed_now"], signed_by=reviewer)


# ---- the month -------------------------------------------------------------------------------------------------

def credit_month(company, col: dict[str, Any], rec: dict[str, Any], profile=None) -> dict[str, Any]:
    """Run credit control for the month. Returns {lapses, money}; rec["money"] and rec["cleared"] are updated."""
    desk: CreditDesk = company.credit
    mt = company.money
    today, due = company.today, collection_date(company.today)
    desk._tally = Counter()
    lapses: list[str] = []
    money = rec["money"]
    paid = col["paid"]

    # 1. cases whose grace period has ended
    for pid, case in list(desk.cases.items()):
        if case["opened_month"] == company.month_id or case.get("review_id"):
            continue
        p = company.policies[pid]
        if p["status"] != "in_force":
            _close(company, case, {"cancelled": "cancelled"}.get(p["status"], "ended"))
            continue
        if p["arrears_gbp"] <= 0.005:
            _close(company, case, "paid_up")
            continue
        if paid.get(pid) is True:
            _ask_support(company, case, "spread_arrears")
            continue
        if today < case["grace_ends"]:
            continue
        res = company.orchestrator.run_agent(pid, "credit_control", inputs={"task": "lapse_check", "case": _view(case)})
        out = res.output
        if out["decision"] == "lapse":
            if _lapse(company, case):
                lapses.append(pid)
        elif out["decision"] == "lapse_needs_sign_off":
            r = company._open_review("lapse_flagged_customer", pid, "credit_control",
                                     {"arrears_case": case["case_id"], "flags": out["flags"], "proposal": "lapse",
                                      "owed_gbp": p["arrears_gbp"]})
            case["review_id"] = r.review_id
            desk._tally["lapse_sign_off_asked"] += 1
        else:  # something is missing from the record: send what's missing, give another grace period
            desk._tally["lapse_held"] += 1
            case["grace_ends"] = add_days(today, 30)
            if company.queue is not None:
                company.queue.move_due(case["case_id"], case["grace_ends"])
            if not any(m.startswith("letters") for m in out["missing"]):
                continue
            plan = company.orchestrator.run_agent(pid, "credit_control", inputs={"task": "plan", "case": {
                **_view(case), "due": today}}).output
            sent = {c["day"] for c in case["contacts"]}
            for c in plan["contacts"]:
                if c["day"] not in sent:
                    _send(company, case, c)

    # 2. premiums missed this month
    unpaid = [r for r in col["results"] if not r["paid"]] + [
        {"policy_id": b["policy_id"], "amount": b["amount"], "code": None,
         "reference": reference(b["policy_id"], today[:7])} for b in col["run"]["not_collected"]]
    for r in unpaid:
        pid = r["policy_id"]
        p = company.policies[pid]
        if p.get("visitor") or p["status"] != "in_force" or pid in desk.cases or pid in lapses:
            continue
        desk.count += 1
        case = {"case_id": f"AC{desk.count:06d}", "policy_id": pid, "opened": today, "opened_month": company.month_id,
                "code": r["code"], "mandate": p["mandate"], "due": due, "amount": r["amount"], "contacts": [],
                "flags": [], "replies": [], "arrangement": None, "status": "open",
                "profile": {"age": p["age_next_birthday"] - 1 + p["months_in_force"] // 12,
                            "imd_decile": (profile(pid) or {}).get("imd_decile") if profile else None}}
        plan = company.orchestrator.run_agent(pid, "credit_control", inputs={"task": "plan", "case": _view(case)}).output
        case.update(route=plan["route"], grace_ends=plan["grace_ends"], offers=plan["offers"])
        desk.cases[pid] = case
        desk._tally["opened"] += 1
        if company.queue is not None:
            company.queue.open("arrears_case", case["case_id"], "credit_control", "agent", due, plan["grace_ends"],
                               subject=pid, amount=r["amount"])
        desk._tally[f"opened_reason_{r['code'] or 'none'}"] += 1
        _event(company, pid, "credit.opened", case, code=r["code"], amount=r["amount"], grace_ends=plan["grace_ends"])
        if plan["route"] == "claims":
            _send(company, case, plan["contacts"][0])
            _close(company, case, "claims")
            continue
        _run_case(company, case, plan, r, money, rec)

    # 4. restarts
    if desk.behaviour is not None:
        for pid, lp in list(desk.lapsed.items()):
            if lp["status"] != "lapsed" or company.policies[pid].get("visitor"):
                continue
            months = months_between(lp["lapsed_on"], today)
            if months >= 6:
                lp["status"] = "too_late"
                continue
            if months >= 1 and desk.behaviour.reinstates():
                reinstate(company, pid, desk.behaviour.declaration() if months >= 3 else None)
    # Money from restarts (this month's, and any an underwriter agreed earlier in the month) goes in this journal.
    for k, v in desk.pending_money.items():
        money[k] = round(money.get(k, 0.0) + v, 2)
    desk.pending_money = {}
    m = {"month": company.month_id, **{k: desk._tally[k] for k in sorted(desk._tally)},
         "open_cases": len(desk.cases), "lapses": len(lapses)}
    desk.months.append(m)
    return {"lapses": lapses, "summary": m}


def _run_case(company, case: dict, plan: dict, item: dict, money: dict, rec: dict) -> None:
    """Letters, the re-presentation and the customer's reply, in date order within the grace period."""
    desk: CreditDesk = company.credit
    pid = case["policy_id"]
    reply = desk.behaviour.reply(case["code"]) if desk.behaviour is not None else None
    events = [(c["day"], 0, "letter", c) for c in plan["contacts"]]
    if plan["represent_on"]:
        events.append((10, 1, "represent", None))
    if reply is not None:
        events.append((reply.day, 2, "reply", reply))
    for day, _, kind, x in sorted(events, key=lambda e: (e[0], e[1])):
        if case["status"] != "open":
            break
        if kind == "letter":
            _send(company, case, x)
        elif kind == "represent":
            desk._tally["represented"] += 1
            on = plan["represent_on"]
            company.money.book(on, "dd_credit", item["amount"], item["reference"], represented=True)
            if company.money.bank.represent(item, on):
                received_for_arrears(company, company.policies[pid], item["amount"], on,
                                     f"Direct Debit presented again and paid: {pid}", item["reference"],
                                     "credit_control.represent")
                money["arrears_received_gbp"] = round(money.get("arrears_received_gbp", 0.0) + item["amount"], 2)
                rec["cleared"].append(pid)
                desk._tally["represented_paid"] += 1
                _event(company, pid, "credit.represented", case, paid=True, amount=item["amount"])
                _close(company, case, "represented")
            else:
                company.money.book(on, "dd_unpaid", -item["amount"], item["reference"], code="0", represented=True)
                _event(company, pid, "credit.represented", case, paid=False, amount=item["amount"])
        else:
            _handle_reply(company, case, x)


def handle_message(company, pid: str, message: str, wants_then: str | None = None, months: int | None = None) -> dict:
    """A reply from a customer with an open arrears case (also used by scripted tests)."""
    case = company.credit.cases[pid]
    res = company.orchestrator.run_agent(pid, "credit_control", inputs={"task": "read_reply", "message": message})
    out = res.output
    case["replies"].append({"date": company.today, "intent": out["intent"], "flags": out["flags"]})
    company.credit._tally["replies"] += 1
    if out["flags"]:
        flag(company, pid, out["flags"], "reply")
    intent = out["intent"]
    if intent == "write_off":
        company.credit._tally["write_off_asked"] += 1
        _event(company, pid, "credit.letter", case, day=None, date=company.today, letter="CC_NO_WRITE_OFF",
               text=out["reply"]["text"])
        intent = wants_then or "other"
    if intent == "pay_now":
        intent = "move_date"
    if intent == "cancel":
        company._set_policy_status(pid, "cancelled", "cancelled by the customer after a missed premium")
        _event(company, pid, "credit.letter", case, day=None, date=company.today, letter="CC_CANCELLED",
               text="As you asked, your policy has ended.")
        _close(company, case, "cancelled")
    elif intent in ("payment_holiday", "reduce_cover", "shorter_term", "move_date", "new_mandate"):
        if intent == "payment_holiday" and months is None:
            months = company.credit.behaviour.holiday_months() if company.credit.behaviour else 3
        _ask_support(company, case, intent, months if intent == "payment_holiday" else None)
    return out


def _handle_reply(company, case: dict, reply) -> None:
    handle_message(company, case["policy_id"], reply.message, wants_then=reply.then)
    case["replies"][-1]["truth"] = {"wants": reply.wants, "sign": reply.sign}


# ---- outcomes --------------------------------------------------------------------------------------------------

def outcome_gaps(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Saved against lapsed, by group (Consumer Duty outcome monitoring). Cases still open, cancelled by the
    customer, passed to claims or ended for another reason are left out of the rates."""
    done = [c for c in cases if c.get("outcome") in SAVED + ("lapsed",)]

    def rate(cs):
        n = len(cs)
        lapsed = sum(c["outcome"] == "lapsed" for c in cs)
        return {"cases": n, "saved": n - lapsed, "lapsed": lapsed, "saved_rate": round((n - lapsed) / n, 4) if n else None}

    groups = {
        "flagged": lambda c: "showed difficulty" if c["flags"] else "no sign shown",
        "age_band": lambda c: f"{c['profile']['age'] // 10 * 10}s" if c["profile"]["age"] is not None else None,
        "imd_quintile": lambda c: (f"Q{(c['profile']['imd_decile'] + 1) // 2}" if c["profile"]["imd_decile"] else None),
        "reason": lambda c: {"0": "0 refer to payer", "1": "1 instruction cancelled", "B": "B account closed"}.get(
            c["code"], "no instruction"),
    }
    out = {"all": rate(done)}
    for name, key in groups.items():
        by: dict[str, list] = {}
        for c in done:
            g = key(c)
            if g is not None:
                by.setdefault(g, []).append(c)
        out[name] = {g: rate(cs) for g, cs in sorted(by.items())}
    return out


def outcome_counts(cases: list[dict[str, Any]]) -> dict[str, int]:
    return dict(Counter(c.get("outcome", "open") for c in cases))

