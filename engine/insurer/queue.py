"""The team's work queue (build plan section 15).

Every piece of work the Collections and Credit control team does is a ticket with one shape, which later back-office
teams reuse: what it is, who owns it (an agent or a named human role), when it was opened, when it is due, when it
was closed and how.

    kind                       owner                               opened when                     due
    arrears_case               credit_control (agent)              a premium is missed             end of the 30-day grace period
    unmatched_receipt          collections (agent)                 money can't be matched          30 days (then a Finance manager decides)
    reconciliation_difference  finance (agent)                     a bank line and the books differ the month-end close
    month_end_close            finance (agent)                     the month ends                  3 working days after month-end
    support_request            Credit control manager (person)     a holiday beyond the rules      the next review round
    lapse_decision             Customer care lead (person)         a flagged customer's lapse      the next review round
    restart_review             Underwriter (person)                a restart with a health change  the next review round
    close_sign_off             Chief Finance Officer (person)      a close check fails             the next review round
    suspense_decision          Finance manager (person)            money unmatched for 30 days     the next review round

Time in the simulation moves in monthly rounds: each round the agents do the month's work and the simulated people
sign what is waiting for them. So "due" for a person means the next round, and an agent's ticket is on time if it was
closed in the round in which it fell due or earlier. A live team would run rounds daily; the shape doesn't change.

The queue is built as the work happens and holds no personal data: only ids (policy ids, arrears case ids, review ids,
bank line numbers) and amounts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

PERSON_GATES = {"credit_control_exception": "support_request", "lapse_flagged_customer": "lapse_decision",
                "month_end_close": "close_sign_off", "suspense_decision": "suspense_decision",
                "health_based_adverse_decision": "restart_review"}
KINDS = ["arrears_case", "unmatched_receipt", "reconciliation_difference", "month_end_close",
         "support_request", "lapse_decision", "restart_review", "close_sign_off", "suspense_decision"]
LABELS = {"arrears_case": "Missed premium", "unmatched_receipt": "Money not yet matched",
          "reconciliation_difference": "Bank and books differ", "month_end_close": "Close the month",
          "support_request": "Support beyond the rules", "lapse_decision": "Lapse of a customer showing difficulty",
          "restart_review": "Restart with a health change", "close_sign_off": "Sign a close that failed a check",
          "suspense_decision": "Decide on unmatched money"}
CLOSE_WORKING_DAYS = 3
SUSPENSE_DAYS = 30


def working_days_after(d: str, n: int) -> str:
    x = date.fromisoformat(d)
    while n > 0:
        x += timedelta(days=1)
        if x.weekday() < 5:
            n -= 1
    return x.isoformat()


def working_days_between(start: str, end: str) -> int:
    """Working days after start up to and including end (0 if end is on or before start)."""
    x, e, n = date.fromisoformat(start), date.fromisoformat(end), 0
    while x < e:
        x += timedelta(days=1)
        n += x.weekday() < 5
    return n


@dataclass
class WorkQueue:
    tickets: dict[str, dict[str, Any]] = field(default_factory=dict)
    by_ref: dict[str, str] = field(default_factory=dict)
    rounds: list[str] = field(default_factory=list)  # the date of each monthly round
    count: int = 0

    # ---- recording ---------------------------------------------------------------------------------------------
    def start_round(self, today: str) -> None:
        if not self.rounds or self.rounds[-1] != today:
            self.rounds.append(today)

    def open(self, kind: str, ref: str, owner: str, owner_type: str, opened: str, due: str | None,
             subject: str | None = None, amount: float | None = None) -> dict[str, Any]:
        if ref in self.by_ref and self.tickets[self.by_ref[ref]]["closed"] is None:
            return self.tickets[self.by_ref[ref]]
        self.count += 1
        t = {"id": f"T{self.count:06d}", "kind": kind, "ref": ref, "subject": subject, "owner": owner,
             "owner_type": owner_type, "opened": opened, "opened_round": len(self.rounds), "due": due,
             "due_moved": 0, "closed": None, "closed_round": None, "outcome": None, "amount": amount}
        self.tickets[t["id"]] = t
        self.by_ref[ref] = t["id"]
        return t

    def get(self, ref: str) -> dict[str, Any] | None:
        tid = self.by_ref.get(ref)
        return self.tickets[tid] if tid else None

    def move_due(self, ref: str, due: str) -> None:
        t = self.get(ref)
        if t and t["closed"] is None and t["due"] != due:
            t["due"], t["due_moved"] = due, t["due_moved"] + 1

    def close(self, ref: str, closed: str, outcome: str) -> None:
        t = self.get(ref)
        if t and t["closed"] is None:
            t.update(closed=max(closed, t["opened"]), closed_round=len(self.rounds), outcome=outcome)

    # ---- reading -----------------------------------------------------------------------------------------------
    def due_round(self, t: dict[str, Any]) -> int:
        """The round in which a ticket falls due: the first round dated on or after its due date. A person's
        ticket (due None) falls due in the round after it was opened."""
        if t["due"] is None:
            return t["opened_round"] + 1
        for i, d in enumerate(self.rounds, start=1):
            if d >= t["due"]:
                return max(i, t["opened_round"])
        return len(self.rounds) + 1

    def on_time(self, t: dict[str, Any]) -> bool | None:
        """True or False once closed (or once overdue); None while open and not yet due."""
        if t["closed"] is not None:
            return t["closed_round"] <= self.due_round(t)
        return False if len(self.rounds) > self.due_round(t) else None

    def view(self, t: dict[str, Any], today: str) -> dict[str, Any]:
        age = (date.fromisoformat(t["closed"] or today) - date.fromisoformat(t["opened"])).days
        return {**t, "label": LABELS[t["kind"]], "days_open": age, "on_time": self.on_time(t)}

    def open_tickets(self) -> list[dict[str, Any]]:
        return [t for t in self.tickets.values() if t["closed"] is None]

    def round_measures(self, round_no: int) -> dict[str, Any]:
        """What happened in one round (counted from 1), for the monthly dataset."""
        from .money import month_end
        today = month_end(self.rounds[round_no - 1])
        opened = [t for t in self.tickets.values() if t["opened_round"] == round_no]
        closed = [t for t in self.tickets.values() if t["closed_round"] == round_no]
        still = [t for t in self.tickets.values() if t["opened_round"] <= round_no
                 and (t["closed_round"] is None or t["closed_round"] > round_no)]
        due_now = [t for t in self.tickets.values() if self.due_round(t) == round_no]
        met = [t for t in due_now if t["closed_round"] is not None and t["closed_round"] <= round_no]
        oldest = max(((date.fromisoformat(today) - date.fromisoformat(t["opened"])).days for t in still), default=0)
        return {"opened": len(opened), "closed": len(closed), "open": len(still), "oldest_days": max(0, oldest),
                "due": len(due_now), "due_met": len(met),
                "people_opened": sum(t["owner_type"] == "person" for t in opened)}


# ---- hooks used by the company, the money trail and credit control -------------------------------------------------

def queue_of(company) -> WorkQueue | None:
    return getattr(company, "queue", None)


def review_opened(company, review) -> None:
    q = queue_of(company)
    kind = PERSON_GATES.get(review.gate)
    if q is None or kind is None:
        return
    if review.gate == "health_based_adverse_decision" and not review.proposal.get("reinstatement"):
        return
    from .limits import GATES
    opened = company.today
    if review.gate in ("month_end_close", "suspense_decision"):  # raised by the close, after month-end
        from .money import month_end
        opened = working_days_after(month_end(company.today), 1)
    q.open(kind, review.review_id, GATES[review.gate].signer_role, "person", opened, None,
           subject=review.subject_id)


def review_closed(company, review, approve: bool) -> None:
    q = queue_of(company)
    if q is not None:
        q.close(review.review_id, company.today, "approved" if approve else "declined")
