"""Orchestrator: routes each case through the agents, enforces hard limits and
sign-off gates, and writes every step to the ledger.

Customer journey in Phase 0:

    sales -> medical_intake -> underwriting -> [large sum check] -> pricing -> QUOTED
    customer accepts quote -> onboarding -> POLICY_ISSUED

Any step can stop at a human sign-off gate. Only a person holding the gate's
signer role can release it, and the decision is recorded in the ledger.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace
from datetime import date
from typing import Any

from .agents import AGENTS
from .agents.base import Agent, AgentContext
from .agents.pricing import BUYER_BASIS
from .ledger import Ledger
from .limits import GATES, LIMITS
from .models.config import ModelConfig
from .schema import Applicant, Case, CaseStatus, CoverRequest, HealthDeclaration
from .vault import HealthVault

STAGES = ("sales", "medical_intake", "underwriting", "large_sum_check", "pricing")


class Halted(RuntimeError):
    pass


class ReviewError(ValueError):
    pass


def _input_hash(*parts: Any) -> str:
    raw = json.dumps([asdict(p) if hasattr(p, "__dataclass_fields__") else p for p in parts],
                     sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class Orchestrator:
    def __init__(self, ledger: Ledger | None = None, today: str | None = None,
                 models: ModelConfig | None = None):
        self.ledger = ledger if ledger is not None else Ledger()
        self.models = models or ModelConfig()
        self.vault = HealthVault(self.ledger)
        self.today = today or date.today().isoformat()
        self.agents: dict[str, Agent] = {name: cls() for name, cls in AGENTS.items()}
        self.cases: dict[str, Case] = {}
        self._submissions: dict[str, tuple[Applicant, CoverRequest, HealthDeclaration]] = {}
        self._resume: dict[str, str] = {}
        self._submitted_on: dict[str, str] = {}
        self._basis_at_submit: dict[str, dict] = {}
        self.basis: dict = dict(BUYER_BASIS)  # the rating basis in force (default: ONS 2023-25, standard lives, buyer mix); changed only after Chief Actuary sign-off
        # carry on numbering if the ledger file already holds earlier cases
        self._counter = sum(1 for e in self.ledger if e["event"] == "case.submitted")
        self.halted: str | None = None

    # ---- kill switch -------------------------------------------------------
    def halt(self, by: str, reason: str) -> None:
        self.halted = reason
        self.ledger.append(case_id="-", actor=by, actor_type="human", event="system.halt",
                           payload={"reason": reason})

    def resume(self, by: str) -> None:
        self.halted = None
        self.ledger.append(case_id="-", actor=by, actor_type="human", event="system.resume")

    def _check_running(self) -> None:
        if self.halted:
            raise Halted(f"the company is halted: {self.halted}")

    # ---- customer journey --------------------------------------------------
    def submit(self, applicant: Applicant, cover: CoverRequest, health: HealthDeclaration,
               case_id: str | None = None) -> Case:
        self._check_running()
        if case_id is None:
            self._counter += 1
            case_id = f"C{self._counter:06d}"
        case = Case(case_id=case_id, applicant=applicant, cover=cover, status=CaseStatus.IN_PROGRESS)
        case.artefacts["approvals"] = {}
        self.cases[case_id] = case
        self._submissions[case_id] = (applicant, cover, health)
        self._submitted_on[case_id] = self.today
        self._basis_at_submit[case_id] = dict(self.basis)
        self.ledger.append(
            case_id=case_id, actor="orchestrator", actor_type="system", event="case.submitted",
            payload={"cover": asdict(cover), "synthetic": applicant.synthetic,
                     "input_hash": _input_hash(applicant, cover, health)},
        )
        self._advance(case, "sales")
        return case

    def accept_quote(self, case_id: str) -> Case:
        self._check_running()
        case = self.cases[case_id]
        if case.status is not CaseStatus.QUOTED:
            raise ValueError(f"case {case_id} is {case.status.value}, not quoted")
        self.ledger.append(case_id=case_id, actor="customer", actor_type="customer",
                           event="quote.accepted", payload={"quote_id": case.artefacts["pricing"]["quote_id"]})
        res = self._run(case, "onboarding")
        if res.output.get("issued"):
            self._close(case, CaseStatus.POLICY_ISSUED, "policy issued")
        else:
            self._close(case, CaseStatus.WITHDRAWN, "failed identity or sanctions checks")
        return case

    def decline_quote(self, case_id: str) -> Case:
        case = self.cases[case_id]
        if case.status is not CaseStatus.QUOTED:
            raise ValueError(f"case {case_id} is {case.status.value}, not quoted")
        self.ledger.append(case_id=case_id, actor="customer", actor_type="customer", event="quote.declined")
        return self._close(case, CaseStatus.WITHDRAWN, "customer did not take up the quote")

    # ---- human sign-off ----------------------------------------------------
    def pending_reviews(self) -> list[dict[str, Any]]:
        out = []
        for c in self.cases.values():
            if c.status is CaseStatus.PENDING_HUMAN:
                g = GATES[c.pending_gate]
                out.append({"case_id": c.case_id, "gate": g.name, "signer_role": g.signer_role,
                            "why": g.why, "underwriting": c.artefacts.get("underwriting"),
                            "sum_assured": c.cover.sum_assured})
        return out

    def review(self, case_id: str, reviewer: str, role: str, approve: bool, note: str = "",
               rating_multiplier: float | None = None, actor_type: str = "human", postpone: bool = False) -> Case:
        self._check_running()
        case = self.cases[case_id]
        if case.status is not CaseStatus.PENDING_HUMAN:
            raise ReviewError(f"case {case_id} is not waiting for a human")
        gate = GATES[case.pending_gate]
        if role != gate.signer_role:
            self.ledger.append(case_id=case_id, actor=reviewer, actor_type=actor_type, event="review.refused",
                               payload={"gate": gate.name, "role": role, "required": gate.signer_role})
            raise ReviewError(f"gate {gate.name} needs a {gate.signer_role}, not a {role}")
        if not reviewer.strip():
            raise ReviewError("reviewer name is required")
        if rating_multiplier is not None and not 1.0 <= rating_multiplier <= LIMITS.max_rating_multiplier:
            raise ReviewError(f"rating multiplier must be between 1.0 and {LIMITS.max_rating_multiplier}")

        if postpone and (approve or gate.name != "underwriting_referral"):
            raise ReviewError("only a referral that is not approved can be postponed")
        self.ledger.append(case_id=case_id, actor=reviewer, actor_type=actor_type, event="human.review",
                           payload={"gate": gate.name, "role": role, "approve": approve, "note": note,
                                    "rating_multiplier": rating_multiplier, **({"postpone": True} if postpone else {})})
        case.artefacts["approvals"][gate.name] = {"by": reviewer, "approve": approve}
        case.pending_gate = None
        case.status = CaseStatus.IN_PROGRESS
        uw = case.artefacts.get("underwriting", {})

        if gate.name == "health_based_adverse_decision":
            if approve:  # the person confirms the agent's decline or postponement
                status = CaseStatus.DECLINED if uw["outcome"] == "decline" else CaseStatus.POSTPONED
                return self._close(case, status, f"{uw['outcome']} confirmed by {gate.signer_role}")
            if rating_multiplier is None:
                raise ReviewError("overriding a decline needs a rating multiplier")
            self._human_terms(case, reviewer, rating_multiplier)
            return self._advance(case, "large_sum_check")

        if gate.name == "underwriting_referral":
            if not approve and postpone:  # e.g. a condition outside the manual: wait for medical evidence
                return self._close(case, CaseStatus.POSTPONED, f"postponed by {gate.signer_role}: needs medical evidence")
            if not approve:
                return self._close(case, CaseStatus.DECLINED, f"declined by {gate.signer_role}")
            self._human_terms(case, reviewer, rating_multiplier or uw["rating_multiplier"])
            return self._advance(case, "large_sum_check")

        if gate.name == "large_sum_assured":
            if not approve:
                return self._close(case, CaseStatus.DECLINED, "sum assured not approved")
            return self._advance(case, "pricing")

        raise ReviewError(f"no handler for gate {gate.name}")

    # ---- third-party replay ------------------------------------------------
    def replay(self, case_id: str) -> dict[str, Any]:
        """Re-run a case's automated steps from its original inputs in a fresh
        company and check every agent gives the same output and reasons."""
        applicant, cover, health = self._submissions[case_id]
        twin = Orchestrator(today=self._submitted_on.get(case_id, self.today), models=self.models)
        twin.basis = dict(self._basis_at_submit.get(case_id, self.basis))
        twin.submit(applicant, cover, health, case_id=case_id)

        def decisions(ledger: Ledger):
            return [(e["actor"], e["version"], e["payload"]["output"], e["payload"]["reasons"])
                    for e in ledger.for_case(case_id) if e["event"] == "agent.decision"]

        new = decisions(twin.ledger)
        old = decisions(self.ledger)[: len(new)]
        diffs = [{"step": i, "agent": n[0], "original": o, "replayed": n}
                 for i, (o, n) in enumerate(zip(old, new)) if o != n]
        return {"case_id": case_id, "steps_compared": len(new), "match": not diffs and len(old) == len(new),
                "differences": diffs}

    # ---- internals ---------------------------------------------------------
    def _run(self, case: Case, agent_name: str):
        inputs = {}
        if agent_name == "medical_intake":
            inputs = {"health": self._submissions[case.case_id][2]}
        elif agent_name == "pricing":
            inputs = {"basis": self._basis_at_submit.get(case.case_id, self.basis)}
        res = self.run_agent(case.case_id, agent_name, case, inputs)
        case.artefacts[agent_name] = res.output
        return res

    def run_agent(self, subject_id: str, agent_name: str, case: Case | None = None,
                  inputs: dict[str, Any] | None = None):
        """Run one agent and write its decision to the ledger. Used for new
        business (subject = case id) and for the in-force book (subject = a
        policy, claim or month id)."""
        self._check_running()
        agent = self.agents[agent_name]
        ctx = AgentContext(vault=self.vault, today=self.today, inputs=inputs or {},
                           provider=self.models.provider_for(agent_name))
        res = agent.run(case, ctx)
        used_model = bool(res.model) and "error" not in res.model
        self.ledger.append(
            case_id=subject_id, actor=agent.name, actor_type="agent", event="agent.decision",
            version=agent.version,
            payload={"output": res.output, "reasons": list(res.reasons), "needs_human": res.needs_human,
                     "owner": agent.owner, "implementation": "model" if used_model else "rules",
                     "model": res.model, "input_hash": _input_hash(inputs or {})},
        )
        return res

    def _advance(self, case: Case, stage: str) -> Case:
        for s in STAGES[STAGES.index(stage):]:
            if s == "sales":
                if not self._run(case, "sales").output["eligible"]:
                    return self._close(case, CaseStatus.WITHDRAWN, "outside product rules")
            elif s == "medical_intake":
                case.health_ref = self._run(case, "medical_intake").output["health_ref"]
            elif s == "underwriting":
                res = self._run(case, "underwriting")
                if res.needs_human:
                    return self._open_gate(case, res.needs_human)
            elif s == "large_sum_check":
                if (case.cover.sum_assured > LIMITS.auto_accept_max_sum_assured
                        and "large_sum_assured" not in case.artefacts["approvals"]):
                    return self._open_gate(case, "large_sum_assured")
            elif s == "pricing":
                self._run(case, "pricing")
                case.status = CaseStatus.QUOTED
                self.ledger.append(case_id=case.case_id, actor="orchestrator", actor_type="system",
                                   event="case.quoted", payload={"quote": case.artefacts["pricing"]})
        return case

    def _human_terms(self, case: Case, reviewer: str, multiplier: float) -> None:
        uw = dict(case.artefacts["underwriting"])
        uw.update(outcome="accept" if multiplier == 1 else "rate_up", rating_multiplier=multiplier,
                  decided_by=reviewer)
        case.artefacts["underwriting"] = uw

    def _open_gate(self, case: Case, gate: str) -> Case:
        case.status = CaseStatus.PENDING_HUMAN
        case.pending_gate = gate
        self.ledger.append(case_id=case.case_id, actor="orchestrator", actor_type="system",
                           event="gate.opened", payload={"gate": gate, "signer_role": GATES[gate].signer_role})
        return case

    def _close(self, case: Case, status: CaseStatus, reason: str) -> Case:
        case.status = status
        self.ledger.append(case_id=case.case_id, actor="orchestrator", actor_type="system",
                           event="case.closed", payload={"status": status.value, "reason": reason})
        return case
