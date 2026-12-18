"""Health vault: the only place health data is kept.

Health data is special category data under UK GDPR. The vault enforces who
may write and read it, in code, and records every access in the ledger.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

from .ledger import Ledger
from .schema import HealthDeclaration

WRITERS = frozenset({"medical_intake"})
READERS = frozenset({"medical_intake", "underwriting", "claims"})


class VaultAccessDenied(PermissionError):
    pass


class HealthVault:
    def __init__(self, ledger: Ledger):
        self._ledger = ledger
        self._records: dict[str, Any] = {}

    def put(self, agent: str, case_id: str, record: HealthDeclaration | dict[str, Any], purpose: str) -> str:
        if agent not in WRITERS:
            self._deny(agent, case_id, "write", purpose)
        data = asdict(record) if isinstance(record, HealthDeclaration) else record
        key = "hv_" + hashlib.sha256(json.dumps([case_id, data], sort_keys=True, default=str).encode()).hexdigest()[:16]
        self._records[key] = record
        self._ledger.append(
            case_id=case_id, actor=agent, actor_type="agent", event="vault.write",
            payload={"key": key, "purpose": purpose},
        )
        return key

    def get(self, agent: str, case_id: str, key: str, purpose: str):
        if agent not in READERS:
            self._deny(agent, case_id, "read", purpose)
        self._ledger.append(
            case_id=case_id, actor=agent, actor_type="agent", event="vault.read",
            payload={"key": key, "purpose": purpose},
        )
        return self._records[key]

    def _deny(self, agent: str, case_id: str, op: str, purpose: str):
        self._ledger.append(
            case_id=case_id, actor=agent, actor_type="agent", event="vault.denied",
            payload={"op": op, "purpose": purpose},
        )
        raise VaultAccessDenied(f"{agent} may not {op} health data")
