"""Shared case schema used by every agent.

Everything here is plain data. Agents read a Case and return an AgentResult;
only the Orchestrator changes a Case's status.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class CaseStatus(str, Enum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    PENDING_HUMAN = "pending_human"
    QUOTED = "quoted"
    POLICY_ISSUED = "policy_issued"
    DECLINED = "declined"
    POSTPONED = "postponed"
    WITHDRAWN = "withdrawn"
    HALTED = "halted"


class UnderwritingOutcome(str, Enum):
    ACCEPT = "accept"
    RATE_UP = "rate_up"
    REFER = "refer"
    POSTPONE = "postpone"
    DECLINE = "decline"


@dataclass(frozen=True)
class MedicalCondition:
    code: str  # internal condition code, e.g. "T2_DIABETES"
    years_since_diagnosis: int
    controlled: bool = True


@dataclass(frozen=True)
class HealthDeclaration:
    """What the applicant tells us, plus what a GP report would add.

    In Phase 0 this is always synthetic. It is special category data and is
    only ever stored in the HealthVault, never on the Case itself.
    """

    height_cm: float
    weight_kg: float
    smoker: bool
    units_alcohol_per_week: int
    conditions: tuple[MedicalCondition, ...] = ()
    family_history_early_heart_disease: bool = False


@dataclass(frozen=True)
class Applicant:
    applicant_id: str
    first_name: str
    last_name: str
    date_of_birth: str  # ISO date
    postcode: str
    occupation_class: int  # 1 (office) to 4 (hazardous)
    email: str
    synthetic: bool = True
    # Used only for monitoring fairness across groups (Risk and Compliance) and
    # by the simulated world. No underwriting or pricing rule reads them.
    sex: str | None = None  # "F" or "M"
    region: str | None = None  # ONS region code, e.g. E12000007
    imd_decile: int | None = None  # 1 = most deprived tenth of areas in England


@dataclass(frozen=True)
class CoverRequest:
    sum_assured: int  # GBP
    term_years: int
    product: str = "level_term_life"


@dataclass
class Case:
    case_id: str
    applicant: Applicant
    cover: CoverRequest
    health_ref: str | None = None  # key into the HealthVault
    status: CaseStatus = CaseStatus.NEW
    artefacts: dict[str, Any] = field(default_factory=dict)  # outputs keyed by agent
    pending_gate: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass(frozen=True)
class AgentResult:
    agent: str
    agent_version: str
    output: dict[str, Any]
    reasons: tuple[str, ...] = ()
    needs_human: str | None = None  # name of a sign-off gate, if the agent asks for one
    model: dict[str, Any] | None = None  # provider, vendor, model and request hash, if a model was used
