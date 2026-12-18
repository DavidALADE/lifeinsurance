"""The sandbox running inside a visitor's web browser (via Pyodide).

The public website loads this package into the browser and calls `call()` for
every button press, so the same code answers as with `python -m insurer sandbox`,
but nothing runs on a server, no key is needed, and nobody has to be online.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qsl

from .server import Sandbox, dispatch

_sandbox: Sandbox | None = None


def reset(today: str | None = None) -> None:
    global _sandbox
    _sandbox = Sandbox(today=today)


def call(method: str, path: str, body_json: str = "") -> str:
    """Answer one API call. Returns JSON: {"status": int, "payload": ...}."""
    if _sandbox is None:
        reset()
    path, _, qs = path.partition("?")
    try:
        body = json.loads(body_json) if body_json else {}
        if not isinstance(body, dict):
            raise ValueError
    except ValueError:
        return json.dumps({"status": 400, "payload": {"error": "body must be a JSON object"}})
    status, payload = dispatch(_sandbox, method.upper(), path, body, dict(parse_qsl(qs)))
    return json.dumps({"status": status, "payload": payload}, default=str)
