"""The whole company, month by month: new business, the in-force book, money,
reserves, oversight and reporting.

New business goes through the Orchestrator exactly as in Phase 0. This module
adds everything after a policy is issued. Each month:

    1. new business       sales, medical intake, underwriting, pricing, onboarding
    2. collections        Collections runs the Direct Debits through the simulated bank; money is matched,
                          the bank reconciled and the books closed (section 13); Credit Control works every
                          missed premium: letters, support, and a lapse only with a full record (section 14)
    3. customer contacts  Customer Service triages messages and handles complaints
    4. claims             Claims assesses deaths reported by the simulated world
    5. investment         Investment rebalances assets to the liabilities, inside the mandate
    6. reserving          Actuarial values reserves and capital
    7. oversight          Risk and Compliance reviews the month (second line)
    8. reporting          Regulatory Reporting drafts returns each quarter
    9. audit              Internal Audit re-performs a sample (third line)

Agents prepare decisions; anything behind a sign-off gate waits in
`reviews` until a person holding the right role signs. Every step is in the
ledger. Money is fake.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .agents.investment import BUCKETS
from .limits import GATES
from .orchestrator import Orchestrator, ReviewError
from .schema import Case, CaseStatus

INITIAL_CAPITAL_GBP = 5_000_000.0  # fake money; well above the PRA minimum for a life insurer


def NEW_MONEY_FIELDS() -> dict[str, Any]:
    """Section 13: each policy's Direct Debit instruction and what it owes."""
    from .credit import MONEY_FIELDS
    return {"mandate": "active", "arrears_gbp": 0.0, "last_amount": None, "unpaid_refs": [], **MONEY_FIELDS()}


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, min(d.day, 28))


@dataclass
class Review:
    review_id: str
    gate: str
    subject_id: str
    opened: str
    agent: str
    proposal: dict[str, Any]
    status: str = "pending"  # pending, approved, rejected


@dataclass
class Company:
    orchestrator: Orchestrator
    start: str = "2027-01-01"
    assets: dict[str, float] = field(default_factory=lambda: {"cash": INITIAL_CAPITAL_GBP, **{b: 0.0 for b in BUCKETS}})
    policies: dict[str, dict[str, Any]] = field(default_factory=dict)
    reviews: dict[str, Review] = field(default_factory=dict)
    complaints: dict[str, dict[str, Any]] = field(default_factory=dict)
    claims: dict[str, dict[str, Any]] = field(default_factory=dict)
    monthly: list[dict[str, Any]] = field(default_factory=list)
    month_marks: list[int] = field(default_factory=list)  # ledger length when each month began (section 16)
    month_index: int = 0
    curve: dict[int, float] | None = None  # this month's gilt spot curve, if markets are simulated
    filings: list[dict[str, Any]] = field(default_factory=list)
    actual_deaths: int = 0
    expected_deaths: float = 0.0
    money: Any = None  # the money trail (section 13): set by the simulation, see insurer/money.py
    credit: Any = None  # credit control (section 14): set by the simulation, see insurer/credit.py
    queue: Any = None  # the team's work queue (section 15): set by the simulation, see insurer/queue.py
    books: Any = None  # the general ledger (section 17): set by the simulation, see insurer/books.py
    payables: Any = None  # suppliers and the payment run (section 18): set by the simulation, see insurer/payables.py
    capital: Any = None  # capital ladder, cash and reinsurance (section 19): set by the simulation, see insurer/capital.py

    def __post_init__(self):
        self.orchestrator.today = self.start
        self.ledger.append(case_id="-", actor="orchestrator", actor_type="system", event="company.opened",
                           payload={"initial_capital_gbp": INITIAL_CAPITAL_GBP, "start": self.start,
                                    "models": self.orchestrator.models.describe()})

    # ---- helpers -----------------------------------------------------------
    @property
    def ledger(self):
        return self.orchestrator.ledger

    @property
    def today(self) -> str:
        return self.orchestrator.today

    @property
    def month_id(self) -> str:
        return f"M{self.today[:7]}"

    def in_force(self) -> list[dict[str, Any]]:
        return [p for p in self.policies.values() if p["status"] == "in_force"]

    def _open_review(self, gate: str, subject_id: str, agent: str, proposal: dict[str, Any]) -> Review:
        r = Review(f"R{len(self.reviews) + 1:06d}", gate, subject_id, self.today, agent, proposal)
        self.reviews[r.review_id] = r
        self.ledger.append(case_id=subject_id, actor="orchestrator", actor_type="system", event="gate.opened",
                           payload={"gate": gate, "signer_role": GATES[gate].signer_role, "review_id": r.review_id,
                                    "agent": agent})
        from .queue import review_opened
        review_opened(self, r)
        return r

    def pending_reviews(self) -> list[dict[str, Any]]:
        out = [{"review_id": r.review_id, "gate": r.gate, "signer_role": GATES[r.gate].signer_role,
                "subject_id": r.subject_id, "opened": r.opened, "agent": r.agent, "proposal": r.proposal}
               for r in self.reviews.values() if r.status == "pending"]
        return out + [{"review_id": c["case_id"], "subject_id": c["case_id"], "opened": None, **c}
                      for c in self.orchestrator.pending_reviews()]

    # ---- 1. new business -----------------------------------------------------
    def new_business(self, applications, accepts) -> list[Case]:
        """applications: [(applicant, cover, declared_health)]; accepts(case) -> bool decides
        whether the (simulated) customer takes the quote."""
        cases = []
        if self.capital is not None and self.capital.new_business_share < 1:  # section 19: the capital ladder
            keep = round(len(applications) * self.capital.new_business_share)
            self.capital.turned_away += len(applications) - keep
            applications = applications[:keep]
        for applicant, cover, health in applications:
            case = self.orchestrator.submit(applicant, cover, health)
            cases.append(case)
            self.quote_decision(case, accepts)
        return cases

    def quote_decision(self, case: Case, accepts) -> None:
        if case.status is CaseStatus.QUOTED:
            if accepts(case):
                self.accept_quote(case.case_id)
            else:
                self.orchestrator.decline_quote(case.case_id)

    def accept_quote(self, case_id: str) -> Case:
        case = self.orchestrator.accept_quote(case_id)
        if case.status is CaseStatus.POLICY_ISSUED:
            ob, uw = case.artefacts["onboarding"], case.artefacts["underwriting"]
            self.policies[ob["policy_id"]] = {
                "policy_id": ob["policy_id"], "case_id": case.case_id, "status": "in_force",
                "applicant_id": case.applicant.applicant_id,
                "start_date": ob["start_date"], "end_date": ob["end_date"],
                "cancellation_window_ends": ob["cancellation_window_ends"],
                "sum_assured": case.cover.sum_assured, "term_years": case.cover.term_years,
                "monthly_premium_gbp": ob["monthly_premium_gbp"],
                "age_next_birthday": case.artefacts["sales"]["age_next_birthday"],
                "rating_multiplier": uw["rating_multiplier"], "smoker": uw["smoker"],
                "occupation_class": case.applicant.occupation_class,
                "months_in_force": 0, "missed": 0, "premiums_paid_gbp": 0.0, "issued_month": self.month_index,
                **NEW_MONEY_FIELDS(),
                "basis": self.orchestrator._basis_at_submit.get(case.case_id, self.orchestrator.basis),
            }
        return case

    # ---- visitors' policies (build plan section 8) ---------------------------
    def adopt_visitor_policy(self, v: dict[str, Any]) -> None:
        """Add a visitor's fictional policy from the live website to the book, anonymised. Its premiums, reserves,
        solvency and investments are run with the rest of the book; its real events (cancellation, lapse, claims)
        come from the website, so the simulated world never invents payments, contacts or deaths for it."""
        self.policies[v["id"]] = {
            "policy_id": v["id"], "case_id": None, "visitor": True, "status": "in_force", "applicant_id": None,
            "start_date": v["start_date"], "end_date": v["end_date"], "cancellation_window_ends": None,
            "sum_assured": v["sum_assured"], "term_years": v["term_years"], "monthly_premium_gbp": v["monthly_premium"],
            "age_next_birthday": v["age_next_birthday"], "rating_multiplier": v.get("rating_multiplier") or 1.0,
            "smoker": v["smoker"], "occupation_class": v.get("occupation_class", 1),
            "months_in_force": 0, "missed": 0, "premiums_paid_gbp": 0.0, "issued_month": self.month_index,
            **NEW_MONEY_FIELDS(),
            "basis": self.orchestrator.basis,
        }
        self.ledger.append(case_id=v["id"], actor="orchestrator", actor_type="system", event="policy.adopted",
                           payload={"source": "website", "underwriting_outcome": v.get("underwriting_outcome"),
                                    "sum_assured": v["sum_assured"], "term_years": v["term_years"]})

    VISITOR_STATUS = {"cancelled_cooling_off": "cancelled", "cancelled": "cancelled", "lapsed": "lapsed", "expired": "expired",
                      "claim_paid": "claim_paid", "avoided": "claim_declined", "claim_declined": "claim_declined"}

    def end_visitor_policy(self, v: dict[str, Any]) -> None:
        """Apply how a visitor's policy ended on the website: refunds and claim payments go through Finance."""
        p, c = self.policies.get(v["id"]), v["closure"]
        if p is None or p["status"] != "in_force":
            return
        claim = v.get("claim")
        if claim:
            self.actual_deaths += 1
            cid = f"CL-{v['id']}"
            self.claims[cid] = {"claim_id": cid, "decision": claim["decision"], "amount_gbp": claim["amount_gbp"],
                                "premium_refund_gbp": claim["premium_refund_gbp"], "policy_id": v["id"], "opened": self.today,
                                "status": "settled", "paid_gbp": claim["amount_gbp"], "refund_gbp": claim["premium_refund_gbp"],
                                "settled": self.today, "sum_assured": p["sum_assured"], "reasons": ["DECIDED_ON_WEBSITE"]}
            self._owe(claim["amount_gbp"], claim["premium_refund_gbp"], cid)
        elif c.get("refund_gbp"):
            self._owe(0.0, c["refund_gbp"], v["id"])
        self._set_policy_status(v["id"], self.VISITOR_STATUS.get(c["type"], "cancelled"), f"website: {c['type']}")

    # ---- 2. collections ------------------------------------------------------
    def collect(self, paid: dict[str, bool | None], claims_paid=(), refunds=(), cleared=(), money=None,
                amounts=None, lapses=None, supplier_payments=None) -> dict[str, Any]:
        """paid: True collected, False unpaid, None nothing due (a payment holiday). lapses: decided by credit
        control (section 14); without it the old two-missed-payments rule applies (no credit control run)."""
        from .capital import ceded_shares
        from .reinsurance import share
        claims_paid = list(claims_paid)
        pols = self.in_force()
        cleared = set(cleared)
        # With the money trail, every policy in force at the collection is in `paid`; one restarted later in the
        # month (section 14) had nothing collected this month.
        default = True if amounts is None else None
        amounts = amounts or {}
        res = self.orchestrator.run_agent(self.month_id, "finance", inputs={
            "month": self.month_id,
            "collections": [{"policy_id": p["policy_id"], "premium_gbp": p["monthly_premium_gbp"],
                             "amount_gbp": amounts.get(p["policy_id"], p["monthly_premium_gbp"]),
                             "paid": paid.get(p["policy_id"], default), "missed_before": p["missed"]} for p in pols],
            "claims_paid_gbp": list(claims_paid), "premium_refunds_gbp": list(refunds),
            "new_policies": sum(1 for p in pols if p["issued_month"] == self.month_index),
            **({"arrears_cleared": sorted(cleared), "money": money} if money is not None else {}),
            **({"lapses": sorted(lapses)} if lapses is not None else {}),
            **({"supplier_payments_gbp": supplier_payments} if supplier_payments is not None else {}),
            **({"treaty": self.capital.treaty, "ceded_shares": ceded_shares(self, pols)} if self.capital is not None else {}),
            **({"claims_paid_shares": [share(sa, self.capital.treaty) for sa in self._paid_sa]}
               if self.capital is not None and len(self._paid_sa) == len(claims_paid) else {}),
        })
        out = res.output
        for p in pols:
            got = paid.get(p["policy_id"], default)
            if got is None:
                continue
            if got or p["policy_id"] in cleared:
                p["missed"] = 0
                p["premiums_paid_gbp"] = round(p["premiums_paid_gbp"] + amounts.get(p["policy_id"], p["monthly_premium_gbp"]), 2)
            else:
                p["missed"] += 1
        for pid in out["lapses"]:
            self._set_policy_status(pid, "lapsed", "grace period ended: premiums unpaid after letters and support "
                                                   "(credit control)" if lapses is not None
                                    else "missed two Direct Debits in a row")
        self.assets["cash"] += out["net_cash_flow_gbp"]
        return out

    def _set_policy_status(self, pid: str, status: str, reason: str) -> None:
        self.policies[pid]["status"] = status
        self.ledger.append(case_id=pid, actor="orchestrator", actor_type="system", event="policy.status",
                           payload={"status": status, "reason": reason})

    # ---- 3. customer contacts ------------------------------------------------
    def contact(self, policy_id: str, message: str, facts: dict[str, Any]) -> dict[str, Any]:
        pol = self.policies[policy_id]
        res = self.orchestrator.run_agent(policy_id, "customer_service", inputs={
            "message": message, "facts": facts, "received": self.today,
            "policy": {k: pol[k] for k in ("policy_id", "status", "start_date", "cancellation_window_ends")}})
        out = res.output
        if out["intent"] == "complaint":
            cid = f"CP{len(self.complaints) + 1:05d}"
            self.complaints[cid] = {"complaint_id": cid, "policy_id": policy_id, "opened": self.today,
                                    "respond_by": out["respond_by"], "category": out["complaint_category"],
                                    "status": "open", "upheld": None}
            if not res.needs_human and out["uphold"]:
                self._close_complaint(cid, upheld=True)
        if out["intent"] == "cancellation" and pol["status"] == "in_force":
            within = self.today <= pol["cancellation_window_ends"]
            self._set_policy_status(policy_id, "cancelled", "cancelled in the 30-day window" if within
                                    else "cancelled by the customer")
        if out["vulnerable"] and self.credit is not None and policy_id in self.credit.cases:
            from .credit import flag  # section 14: a sign of difficulty from any message reaches credit control
            flag(self, policy_id, out["vulnerability_cues"], "message")
        if res.needs_human:
            self._open_review(res.needs_human, policy_id, "customer_service",
                              {**out, "complaint_id": next((c for c, v in self.complaints.items()
                                                            if v["policy_id"] == policy_id and v["status"] == "open"),
                                                           None)})
        return out

    def _close_complaint(self, cid: str, upheld: bool) -> None:
        c = self.complaints[cid]
        c.update(status="closed", upheld=upheld, closed=self.today)
        self.ledger.append(case_id=c["policy_id"], actor="orchestrator", actor_type="system",
                           event="complaint.closed", payload={"complaint_id": cid, "upheld": upheld})

    # ---- 4. claims -----------------------------------------------------------
    def claim(self, policy_id: str, notification: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
        pol = self.policies[policy_id]
        case = self.orchestrator.cases[pol["case_id"]]
        res = self.orchestrator.run_agent(policy_id, "claims", case=case, inputs={
            "policy": pol, "notification": notification, "evidence": evidence})
        out = res.output
        self.actual_deaths += 1
        self.claims[out["claim_id"]] = {**out, "policy_id": policy_id, "opened": self.today, "status": "open",
                                        "sum_assured": pol["sum_assured"], "reasons": list(res.reasons)}
        self._set_policy_status(policy_id, "claim_notified", "death notified")
        if res.needs_human:
            self._open_review("claim_decision", policy_id, "claims", out)
        else:
            self._settle_claim(out["claim_id"], out["amount_gbp"], out["premium_refund_gbp"])
        return out

    def _settle_claim(self, claim_id: str, amount: float, refund: float) -> None:
        c = self.claims[claim_id]
        c.update(status="settled", paid_gbp=amount, refund_gbp=refund, settled=self.today)
        self._owe(amount, refund, claim_id)
        self.ledger.append(case_id=c["policy_id"], actor="orchestrator", actor_type="system", event="claim.settled",
                           payload={"claim_id": claim_id, "decision": c["decision"], "paid_gbp": amount,
                                    "refund_gbp": refund})
        self._set_policy_status(c["policy_id"], "claim_paid" if amount else "claim_declined",
                                f"claim settled: £{amount:,.2f} paid, £{refund:,.2f} premiums refunded")

    _pending_payments: list = field(default_factory=list)
    _pending_sa: list = field(default_factory=list)  # the sum assured behind each payment (section 19: reinsurer's share)
    _paid_sa: list = field(default_factory=list)

    def _settle_or_second(self, r: Review, reviewer: str, claim_id: str, amount: float, refund: float) -> None:
        """Section 18: a claim payment over £250,000 also needs a second Claims person, when the company runs the
        section 18 controls (with a payables desk)."""
        from .limits import LIMITS
        if self.payables is not None and amount > LIMITS.claim_auto_pay_max:
            self._open_review("large_claim_second_signature", r.subject_id, "claims",
                              {"claim_id": claim_id, "amount_gbp": amount, "premium_refund_gbp": refund,
                               "first_signed_by": reviewer, "claim_proposal": r.proposal})
        else:
            self._settle_claim(claim_id, amount, refund)

    def _owe(self, amount: float, refund: float, ref: str) -> None:
        """A claim or premium refund agreed: paid in the month's payment run; owed in the ledger until then."""
        self._pending_payments.append((amount, refund))
        self._pending_sa.append(self.claims[ref]["sum_assured"] if ref in self.claims else 0.0)
        if self.books is not None:
            self.books.post(self.today, f"Claim agreed: {ref}", [("5000", amount), ("2100", -amount)],
                            "claims", "claims", "claim", ref)
            self.books.post(self.today, f"Premiums to refund: {ref}", [("4020", refund), ("2110", -refund)],
                            "claims", "claims", "refund", ref)

    def _assets_moved(self, before: dict[str, float], memo: str, contra: str, actor: str = "investment") -> None:
        if self.books is not None:
            self.books.assets_moved(before, self.assets, self.today, memo, contra, actor, actor)

    # ---- 5 and 6. investment and reserving -----------------------------------
    def liability_profile(self) -> dict[str, float]:
        w = defaultdict(float)
        for p in self.in_force():
            left = p["term_years"] - p["months_in_force"] / 12
            bucket = "gilts_short" if left <= 5 else "gilts_medium" if left <= 15 else "gilts_long"
            w[bucket] += p["sum_assured"]
        total = sum(w.values())
        return {b: (w[b] / total if total else 1 / 3) for b in BUCKETS}

    def invest(self, override_weights: dict[str, float] | None = None) -> dict[str, Any]:
        res = self.orchestrator.run_agent(self.month_id, "investment", inputs={
            "assets": dict(self.assets), "liability_profile": self.liability_profile(),
            "override_weights": override_weights, "curve": self.curve,
            **({"min_cash_gbp": self.capital.liquidity_need_gbp} if self.capital is not None else {})})
        out = res.output
        before = dict(self.assets)
        for k, v in out["income_gbp"].items():
            self.assets[k] += v
        self._assets_moved(before, f"Investment income {self.month_id}", "4200")
        if res.needs_human:
            self._open_review("investment_outside_mandate", self.month_id, "investment", out)
        else:
            self._apply_trades(out["trades_gbp"])
        return out

    def _apply_trades(self, trades: dict[str, float]) -> None:
        before = dict(self.assets)
        for k, v in trades.items():
            self.assets[k] = round(self.assets[k] + v, 2)
        self._assets_moved(before, f"Investment trades {self.month_id} (rebalance to the liabilities)", "4290")

    def mark_to_market(self, new_curve: dict[int, float]) -> float:
        """Revalue gilts for the move in yields since last month. Returns the change in value."""
        from .agents.investment import MATURITY
        change = 0.0
        before = dict(self.assets)
        if self.curve is not None:
            for k in BUCKETS:
                dy = new_curve[MATURITY[k]] - self.curve[MATURITY[k]]
                delta = -self.assets[k] * MATURITY[k] * dy
                self.assets[k] = round(self.assets[k] + delta, 2)
                change += delta
        self.curve = dict(new_curve)
        self._assets_moved(before, f"Gilts revalued to market {self.month_id}", "4300")
        self.ledger.append(case_id=self.month_id, actor="world", actor_type="external", event="market.update",
                           payload={"curve_1y": round(new_curve[1], 5), "curve_10y": round(new_curve[10], 5),
                                    "curve_20y": round(new_curve[20], 5), "revaluation_gbp": round(change, 2)})
        return change

    def value(self) -> dict[str, Any]:
        from .capital import value_inputs as capital_value_inputs
        return self.orchestrator.run_agent(self.month_id, "actuarial", inputs={
            "policies": self.in_force(), "assets_gbp": sum(self.assets.values()), "assets": dict(self.assets),
            "curve": self.curve, "basis": self.orchestrator.basis,
            **({"other_liabilities_gbp": self.books.other_liabilities()} if self.books is not None else {}),
            "claims_outstanding_gbp": round(sum(c.get("amount_gbp", 0.0) for c in self.claims.values()
                                                if c["status"] == "open"), 2),
            "experience": {"actual_deaths": self.actual_deaths, "expected_deaths": self.expected_deaths},
            **(capital_value_inputs(self) if self.capital is not None else {})}).output

    def review_basis(self) -> dict[str, Any]:
        """Yearly: the Actuarial Agent proposes a basis from experience since the last change."""
        res = self.orchestrator.run_agent(f"BASIS-{self.today[:7]}", "actuarial", inputs={
            "task": "basis_review", "basis": self.orchestrator.basis,
            "experience": {"actual_deaths": self.actual_deaths, "expected_deaths": self.expected_deaths}})
        if res.needs_human:
            self._open_review("basis_change", f"BASIS-{self.today[:7]}", "actuarial", res.output)
        return res.output

    # ---- 7, 8, 9. oversight, reporting, audit ----------------------------------
    def metrics(self, actuarial: dict[str, Any]) -> dict[str, Any]:
        today = date.fromisoformat(self.today)
        fairness: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(lambda: {"n": 0, "adverse": 0, "rating": 0.0}))
        for case in self.orchestrator.cases.values():
            uw = case.artefacts.get("underwriting")
            if not uw:
                continue
            a = case.applicant
            age = case.artefacts["sales"]["age_next_birthday"] - 1
            groups = {"sex": a.sex, "imd_quintile": (a.imd_decile + 1) // 2 if a.imd_decile else None,
                      "age_band": f"{age // 10 * 10}s", "region": a.region}
            adverse = uw["outcome"] in ("decline", "postpone")
            for dim, g in groups.items():
                if g is None:
                    continue
                cell = fairness[dim][str(g)]
                cell["n"] += 1
                cell["adverse"] += adverse
                cell["rating"] += uw["rating_multiplier"]
        fair = {dim: {g: {"n": c["n"], "adverse_rate": round(c["adverse"] / c["n"], 4),
                          "avg_rating": round(c["rating"] / c["n"], 3)} for g, c in groups.items()}
                for dim, groups in fairness.items()}
        overdue = sum(1 for c in self.complaints.values()
                      if c["status"] == "open" and self.today > c["respond_by"])
        pending = [{"gate": r["gate"], "days_waiting": (today - date.fromisoformat(r["opened"])).days}
                   for r in self.pending_reviews() if r.get("opened")]
        closed = [c for c in self.complaints.values() if c["status"] == "closed"]
        return {
            "month": self.month_id, "solvency_ratio": actuarial["solvency_ratio"],
            "mortality_experience": actuarial.get("experience"),
            "policies_in_force": len(self.in_force()), "complaints_overdue": overdue,
            "complaint_uphold_rate": round(sum(1 for c in closed if c["upheld"]) / len(closed), 3) if closed else None,
            "claims_settled": sum(1 for c in self.claims.values() if c["status"] == "settled"),
            "pending_reviews": pending, "fairness": fair,
        }

    def oversee(self, actuarial: dict[str, Any]) -> dict[str, Any]:
        return self.orchestrator.run_agent(self.month_id, "risk_compliance",
                                           inputs={"metrics": self.metrics(actuarial)}).output

    def report_quarter(self, actuarial: dict[str, Any]) -> dict[str, Any]:
        q = f"Q{self.today[:4]}-{(int(self.today[5:7]) - 1) // 3 + 1}"
        comp = list(self.complaints.values())
        res = self.orchestrator.run_agent(q, "regulatory_reporting", inputs={
            "quarter": q, "actuarial": actuarial,
            "complaints": {"opened": len(comp), "closed": sum(c["status"] == "closed" for c in comp),
                           "upheld": sum(bool(c["upheld"]) for c in comp),
                           "closed_within_8_weeks": sum(1 for c in comp if c["status"] == "closed"
                                                        and c["closed"] <= c["respond_by"])},
            "claims": {"notified": len(self.claims),
                       "paid_in_full": sum(c["decision"] == "pay_full" for c in self.claims.values()),
                       "paid_gbp": round(sum(c.get("paid_gbp", 0) for c in self.claims.values()), 2)},
        })
        self._open_review("regulatory_return", q, "regulatory_reporting", res.output)
        return res.output

    def audit(self, rng: random.Random, n_cases: int = 5, n_entries: int = 20) -> dict[str, Any]:
        case_ids = sorted(self.orchestrator.cases)
        sample = rng.sample(case_ids, min(n_cases, len(case_ids)))
        replays = []
        for cid in sample:
            r = self.orchestrator.replay(cid)
            replays.append({"case_id": cid, "replay_match": r["match"], "differences": len(r["differences"])})
        decisions = [e for e in self.ledger if e["event"] == "agent.decision"]
        checked = [{"seq": e["seq"], "actor": e["actor"], "has_owner": bool(e["payload"].get("owner")),
                    "has_version": bool(e["version"]), "has_reasons": bool(e["payload"].get("reasons"))}
                   for e in rng.sample(decisions, min(n_entries, len(decisions)))]
        return self.orchestrator.run_agent(self.month_id, "internal_audit", inputs={
            "month": self.month_id, "sample": replays, "entries_checked": checked}).output

    # ---- human sign-off for in-force gates -------------------------------------
    def review(self, review_id: str, reviewer: str, role: str, approve: bool, note: str = "",
               actor_type: str = "human", finding: str = "") -> Review:
        """finding="deliberate_or_reckless" (claim_decision only): the Claims manager finds that a condition the GP
        had discussed was withheld deliberately or recklessly. The insurer must show this (CIDRA s.5(4)), so it
        needs the rules' GP_DISCUSSED_BEFORE_APPLYING flag and a note giving the reasons; the policy is avoided and
        the premiums kept."""
        r = self.reviews.get(review_id)
        if r is None or r.status != "pending":
            raise ReviewError(f"{review_id} is not waiting for a human")
        gate = GATES[r.gate]
        if role != gate.signer_role:
            self.ledger.append(case_id=r.subject_id, actor=reviewer, actor_type=actor_type, event="review.refused",
                               payload={"gate": r.gate, "role": role, "required": gate.signer_role})
            raise ReviewError(f"gate {r.gate} needs a {gate.signer_role}, not a {role}")
        if not reviewer.strip():
            raise ReviewError("reviewer name is required")
        p = r.proposal
        if finding:
            claim = self.claims.get(p.get("claim_id"), {}) if r.gate == "claim_decision" else {}
            if finding != "deliberate_or_reckless" or "GP_DISCUSSED_BEFORE_APPLYING" not in claim.get("reasons", []):
                raise ReviewError("a deliberate or reckless finding needs a claim flagged GP_DISCUSSED_BEFORE_APPLYING")
            if not note.strip():
                raise ReviewError("a deliberate or reckless finding needs a note giving the reasons")
        if r.gate == "large_claim_second_signature" and reviewer == p["first_signed_by"]:
            raise ReviewError("the second signature must come from a different person")
        if r.gate == "reinsurance_choice_cfo" and reviewer == p.get("actuary_signed_by"):
            raise ReviewError("the CFO's signature must come from a different person")
        r.status = "approved" if approve else "rejected"
        from .queue import review_closed
        review_closed(self, r, approve)
        self.ledger.append(case_id=r.subject_id, actor=reviewer, actor_type=actor_type, event="human.review",
                           payload={"gate": r.gate, "role": role, "approve": approve, "note": note,
                                    "review_id": review_id, **({"finding": finding} if finding else {})})
        if r.gate == "claim_decision":
            if finding:
                self.claims[p["claim_id"]]["decision"] = "avoid_keep_premiums"
                self._settle_claim(p["claim_id"], 0.0, 0.0)
            elif approve:
                self._settle_or_second(r, reviewer, p["claim_id"], p["amount_gbp"], p["premium_refund_gbp"])
            else:  # the person overrules the agent in the family's favour
                self._settle_or_second(r, reviewer, p["claim_id"], self.claims[p["claim_id"]]["sum_assured"], 0.0)
        elif r.gate == "large_claim_second_signature":
            if approve:
                self._settle_claim(p["claim_id"], p["amount_gbp"], p["premium_refund_gbp"])
            else:  # sent back: the Claims manager looks again
                self._open_review("claim_decision", r.subject_id, "claims", p["claim_proposal"])
        elif r.gate in ("invoice_exception", "invoice_over_5k", "invoice_over_25k"):
            from .payables import decide_invoice
            decide_invoice(self, r, reviewer, approve)
        elif r.gate in ("capital_step", "capital_step_board"):
            from .capital import decide_step
            decide_step(self, r, reviewer, approve)
        elif r.gate in ("reinsurance_choice", "reinsurance_choice_cfo"):
            from .capital import decide_reinsurance
            decide_reinsurance(self, r, reviewer, approve)
        elif r.gate == "supplier_bank_change":
            from .payables import decide_bank_change
            decide_bank_change(self, r, reviewer, approve)
        elif r.gate == "complaint_rejection" and p.get("complaint_id"):
            self._close_complaint(p["complaint_id"], upheld=not approve)
        elif r.gate == "vulnerable_customer" and p.get("complaint_id") and p.get("intent") == "complaint":
            if p["uphold"]:
                self._close_complaint(p["complaint_id"], upheld=True)
            else:  # support plan agreed; the rejection itself still needs a Complaints handler
                self._open_review("complaint_rejection", r.subject_id, "customer_service", p)
        elif r.gate == "lapse_flagged_customer":
            from .credit import sign_lapse
            sign_lapse(self, r, reviewer, approve)
        elif r.gate == "credit_control_exception":
            from .credit import decide_exception
            decide_exception(self, r, reviewer, approve)
        elif r.gate == "health_based_adverse_decision" and p.get("reinstatement"):
            from .credit import decide_reinstatement
            decide_reinstatement(self, r, reviewer, approve)
        elif r.gate == "month_end_close":
            from .money import sign_close
            sign_close(self, r, reviewer, approve, note)
        elif r.gate == "suspense_decision":
            from .money import decide_suspense
            decide_suspense(self, r, reviewer, approve)
        elif r.gate == "investment_outside_mandate" and approve:
            self._apply_trades(p["trades_gbp"])
        elif r.gate == "basis_change" and approve:
            self.orchestrator.basis = dict(p["proposed_basis"])
            self.actual_deaths, self.expected_deaths = 0, 0.0  # experience restarts against the new basis
            if self.capital is not None:
                self.capital.flags.add("basis_change")
            self.ledger.append(case_id=r.subject_id, actor="orchestrator", actor_type="system", event="basis.changed",
                               payload={"basis": p["proposed_basis"], "signed_by": reviewer})
        elif r.gate == "regulatory_return" and approve:
            filing = {"quarter": p["quarter"], "returns": p["returns"], "filed": self.today,
                      "signed_by": reviewer, "ledger_head": self.ledger.head}
            self.filings.append(filing)
            self.ledger.append(case_id=p["quarter"], actor="orchestrator", actor_type="system", event="return.filed",
                               payload={"quarter": p["quarter"], "signed_by": reviewer, "returns": p["returns"]})
        return r

    # ---- month-end -------------------------------------------------------------
    def close_month(self) -> None:
        from .agents.actuarial import expected_deaths_per_month
        month_expected = expected_deaths_per_month(self.in_force(), self.orchestrator.basis)
        self.expected_deaths += month_expected
        # Whole-run experience, never reset: for the pricing basis validation report (build plan section 10).
        if not hasattr(self, "experience_log"):
            self.experience_log, self._start_basis, self._deaths_so_far = [], dict(self.orchestrator.basis), 0
        total = sum(1 for c in self.claims.values())
        self.experience_log.append({"month": self.month_id, "actual": total - self._deaths_so_far, "expected": round(month_expected, 4),
                                    "expected_on_starting_basis": round(expected_deaths_per_month(self.in_force(), self._start_basis), 4)})
        self._deaths_so_far = total
        for p in self.in_force():
            p["months_in_force"] += 1
            if add_months(date.fromisoformat(p["start_date"]), p["months_in_force"]).isoformat() > p["end_date"]:
                self._set_policy_status(p["policy_id"], "expired", "term ended")
        self.in_force_at_month_end = len(self.in_force())  # sign-offs after the last month-end can change the book
        self.month_index += 1
        self.orchestrator.today = add_months(date.fromisoformat(self.start), self.month_index).isoformat()

    def take_payments(self) -> list[tuple[float, float]]:
        out, self._pending_payments = self._pending_payments, []
        self._paid_sa, self._pending_sa = self._pending_sa, []
        return out
