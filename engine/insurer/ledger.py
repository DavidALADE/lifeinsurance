"""Append-only decision ledger.

Every step any agent or human takes is written here as one JSON line. Each
entry carries the hash of the entry before it, so anyone holding a copy of the
file can check that nothing was edited, removed or reordered (`verify`).

The ledger never holds raw health answers or medical records: those stay in
the HealthVault and the ledger refers to them by key. Underwriting reason codes
(for example "HYPERTENSION_CONTROLLED:+25") are still derived from health data,
so once real people are involved the ledger itself must be access-controlled
and only shared outside the firm in anonymised form.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

GENESIS_HASH = "0" * 64


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _hash(entry_without_hash: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(entry_without_hash).encode()).hexdigest()


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    entries: int
    error: str | None = None


class Ledger:
    """Hash-chained JSON Lines log. Use `path=None` for an in-memory ledger."""

    def __init__(self, path: str | Path | None = None, clock: Callable[[], str] | None = None):
        self.path = Path(path) if path else None
        self._entries: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._clock = clock or (lambda: datetime.now(timezone.utc).isoformat())
        if self.path and self.path.exists():
            with self.path.open() as f:
                self._entries = [json.loads(line) for line in f if line.strip()]

    @property
    def head(self) -> str:
        return self._entries[-1]["hash"] if self._entries else GENESIS_HASH

    def append(
        self,
        *,
        case_id: str,
        actor: str,
        actor_type: str,  # "agent" | "human" | "system"
        event: str,
        payload: dict[str, Any] | None = None,
        version: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            entry = {
                "seq": len(self._entries),
                "ts": self._clock(),
                "case_id": case_id,
                "actor": actor,
                "actor_type": actor_type,
                "event": event,
                "version": version,
                "payload": payload or {},
                "prev_hash": self.head,
            }
            entry["hash"] = _hash(entry)
            self._entries.append(entry)
            if self.path:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a") as f:
                    f.write(_canonical(entry) + "\n")
            return entry

    def __iter__(self) -> Iterator[dict[str, Any]]:
        return iter(list(self._entries))

    def __len__(self) -> int:
        return len(self._entries)

    def for_case(self, case_id: str) -> list[dict[str, Any]]:
        return [e for e in self._entries if e["case_id"] == case_id]

    def verify(self) -> VerifyResult:
        return verify_entries(self._entries)


def verify_entries(entries: list[dict[str, Any]]) -> VerifyResult:
    prev = GENESIS_HASH
    for i, e in enumerate(entries):
        if e.get("seq") != i:
            return VerifyResult(False, i, f"entry {i}: sequence number is {e.get('seq')}")
        if e.get("prev_hash") != prev:
            return VerifyResult(False, i, f"entry {i}: chain broken (prev_hash mismatch)")
        body = {k: v for k, v in e.items() if k != "hash"}
        if _hash(body) != e.get("hash"):
            return VerifyResult(False, i, f"entry {i}: contents changed after writing")
        prev = e["hash"]
    return VerifyResult(True, len(entries))


def verify_file(path: str | Path) -> VerifyResult:
    with Path(path).open() as f:
        return verify_entries([json.loads(line) for line in f if line.strip()])
