"""What each agent did: a public summary of the decision ledger, one entry per agent (build plan section 11).

The nightly run publishes this as ops-data/agents.json so anyone can pick an agent on the How it's run page and see its
recent decisions, its reasons, the version that made them and who signed off. Everything in the simulated company is
synthetic; visitors' policies appear only under their public V- id. Health answers never reach the ledger (they stay
in the HealthVault), so they can't reach this summary either.

    from insurer.sim.activity import agent_activity
    agent_activity(list(company.ledger))
"""

from __future__ import annotations

from collections import Counter, deque
from typing import Any, Iterable

# Which agent's decision each sign-off gate checks.
GATE_AGENT = {
    "large_sum_assured": "underwriting", "underwriting_referral": "underwriting",
    "health_based_adverse_decision": "underwriting", "vulnerable_customer": "customer_service",
    "complaint_rejection": "customer_service", "claim_decision": "claims", "regulatory_return": "regulatory_reporting",
    "basis_change": "actuarial", "month_end_close": "finance", "suspense_decision": "finance",
    "lapse_flagged_customer": "credit_control", "credit_control_exception": "credit_control",
    "invoice_over_5k": "payables", "invoice_over_25k": "payables", "invoice_exception": "payables",
    "supplier_bank_change": "payables", "large_claim_second_signature": "claims",
    "capital_step": "finance", "capital_step_board": "finance", "reinsurance_choice": "finance",
    "reinsurance_choice_cfo": "finance",
}
MAX_TEXT = 400
OWN_SUBJECT = {"suspense_decision"}


def _trim(v: Any) -> Any:
    """Keep records readable: long text cut, long lists shortened (with a count of what was left out)."""
    if isinstance(v, str):
        return v if len(v) <= MAX_TEXT else v[:MAX_TEXT] + "…"
    if isinstance(v, list):
        out = [_trim(x) for x in v[:20]]
        return out + [f"… and {len(v) - 20} more"] if len(v) > 20 else out
    if isinstance(v, dict):
        return {k: _trim(x) for k, x in v.items()}
    return v


def agent_activity(entries: Iterable[dict[str, Any]], recent: int = 20, signed: int = 10) -> dict[str, Any]:
    month = None
    agents: dict[str, dict[str, Any]] = {}
    last: dict[tuple[str, str], dict[str, Any]] = {}  # (case, agent) -> that agent's latest decision on the case
    reviewers: dict[str, Counter] = {}

    def agent(name: str, owner: str | None = None) -> dict[str, Any]:
        a = agents.get(name)
        if a is None:
            a = agents[name] = {"owner": owner, "decisions": 0, "by_month": Counter(), "implementation": Counter(),
                                "reasons": Counter(), "sent_for_sign_off": 0, "versions": [],
                                "_recent": deque(maxlen=recent), "_signed": deque(maxlen=signed)}
        if owner and not a["owner"]:
            a["owner"] = owner
        return a

    review_owner: dict = {}
    for e in entries:
        ev, p = e["event"], e.get("payload") or {}
        if ev == "market.update":
            month = e["case_id"]
        elif ev == "agent.decision":
            a = agent(e["actor"], p.get("owner"))
            a["decisions"] += 1
            a["by_month"][month] += 1
            a["implementation"][p.get("implementation") or "rules"] += 1
            a["reasons"].update(str(r).split(":")[0] for r in p.get("reasons") or [])
            if e.get("version") and e["version"] not in a["versions"]:
                a["versions"].append(e["version"])
            rec = {"month": month, "case": e["case_id"], "version": e.get("version"),
                   "made_by": p.get("implementation") or "rules", "model": p.get("model"),
                   "reasons": list(p.get("reasons") or []), "output": _trim(p.get("output") or {}), "sign_offs": [],
                   "ledger_seq": e["seq"]}
            a["_recent"].append(rec)
            last[(e["case_id"], e["actor"])] = rec
            last[(None, e["actor"])] = rec
        elif ev == "gate.opened":
            owner = p.get("agent") or GATE_AGENT.get(p.get("gate"))  # the agent is named on gates since section 14
            review_owner[p.get("review_id")] = owner
            # A gate on its own subject (an old suspense item) belongs to the agent's latest decision.
            rec = last.get((e["case_id"], owner)) or (last.get((None, owner)) if p.get("gate") in OWN_SUBJECT else None)
            if rec is not None and p.get("gate") in OWN_SUBJECT:
                last[(e["case_id"], owner)] = rec
            if rec is not None:
                rec["sign_offs"].append({"gate": p.get("gate"), "role": p.get("signer_role"), "signed_by": None,
                                         "approved": None, "note": None})
                a = agents[owner]
                a["sent_for_sign_off"] += 1
                if not any(r is rec for r in a["_signed"]):
                    a["_signed"].append(rec)
        elif ev in ("human.review", "review.refused"):
            role = p.get("role") or e["actor"]
            rv = reviewers.setdefault(role, Counter())
            rv["approved" if ev == "human.review" and p.get("approve") else "not_approved"] += 1
            rv["simulated" if e.get("actor_type") == "simulated_human" else "people"] += 1
            rec = last.get((e["case_id"], review_owner.get(p.get("review_id")) or GATE_AGENT.get(p.get("gate"))))
            for s in (rec or {}).get("sign_offs", []):
                if s["gate"] == p.get("gate") and s["signed_by"] is None:
                    s.update(signed_by=e["actor"], approved=bool(p.get("approve")) and ev == "human.review",
                             note=_trim(p.get("note") or ""), by=e.get("actor_type"))
                    break

    out = {}
    for name, a in agents.items():
        out[name] = {
            "owner": a["owner"], "versions": a["versions"], "decisions": a["decisions"],
            "decisions_this_month": a["by_month"].get(month, 0),
            "made_by": dict(a["implementation"]), "sent_for_sign_off": a["sent_for_sign_off"],
            "top_reasons": a["reasons"].most_common(8),
            "recent": list(reversed(a["_recent"])), "recent_sign_offs": list(reversed(a["_signed"])),
        }
    return {"simulated_month": month, "agents": out,
            "reviewers": {k: dict(v) for k, v in sorted(reviewers.items())},
            "note": "Synthetic customers, plus visitors' policies under their public V- id. Health answers never "
                    "enter the ledger. Each decision shows the ledger entry it came from (ledger_seq)."}
