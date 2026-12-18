"""Public sandbox: anyone can apply as a fictional person, see the decision and
why, play the human reviewer, replay a case, and verify the ledger.

Standard library only. Run with:  python -m insurer sandbox --port 8000
"""

from __future__ import annotations

import json
import random
import re
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ..agents.base import Agent
from ..explain import explain_case
from ..ledger import Ledger, _canonical
from ..limits import GATES, LIMITS
from ..orchestrator import Halted, Orchestrator, ReviewError
from ..schema import Applicant, CoverRequest, HealthDeclaration, MedicalCondition
from ..synth.generator import CONDITIONS, synthetic_applicant

STATIC = Path(__file__).parent / "static"
DISCLAIMER = ("Simulation only. Every person is fictional, no money moves, and the underwriting "
              "manual and prices are illustrative. Do not enter real health information.")
MAX_BODY = 20_000
MAX_SIM = {"years": 3, "applicants_per_month": 50}
SIMULATED_NOTE = "signed by the default simulated reviewer, as the agent proposed"


class BadRequest(ValueError):
    pass


def _num(d: dict, key: str, lo: float, hi: float, kind=float):
    try:
        v = kind(d[key])
    except (KeyError, TypeError, ValueError):
        raise BadRequest(f"{key} is required and must be a number")
    if not lo <= v <= hi:
        raise BadRequest(f"{key} must be between {lo} and {hi}")
    return v


def _text(d: dict, key: str, default: str = "", maxlen: int = 60) -> str:
    v = str(d.get(key, default)).strip()[:maxlen]
    return v


def parse_application(body: dict[str, Any], n: int):
    a = body.get("applicant") or {}
    c = body.get("cover") or {}
    h = body.get("health") or {}
    dob = _text(a, "date_of_birth", maxlen=10)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dob):
        raise BadRequest("date_of_birth must look like 1990-05-17")
    known = {code for code, _, _ in CONDITIONS}
    conds = []
    for item in (h.get("conditions") or [])[:10]:
        code = str(item.get("code", "")).upper()
        if code not in known:
            raise BadRequest(f"unknown condition {code}; choose from {sorted(known)}")
        conds.append(MedicalCondition(code, int(_num(item, "years_since_diagnosis", 0, 80, int)),
                                      bool(item.get("controlled", True))))
    applicant = Applicant(
        applicant_id=f"WEB{n:06d}",
        first_name=_text(a, "first_name", "Test") or "Test",
        last_name=_text(a, "last_name", "Person") or "Person",
        date_of_birth=dob,
        postcode=_text(a, "postcode", "SW1A", 8),
        occupation_class=int(_num(a, "occupation_class", 1, 4, int)),
        email="sandbox@example.invalid",
        synthetic=True,
    )
    cover = CoverRequest(sum_assured=int(_num(c, "sum_assured", 1, 10_000_000, int)),
                         term_years=int(_num(c, "term_years", 1, 60, int)))
    health = HealthDeclaration(
        height_cm=_num(h, "height_cm", 120, 230),
        weight_kg=_num(h, "weight_kg", 30, 300),
        smoker=bool(h.get("smoker", False)),
        units_alcohol_per_week=int(_num(h, "units_alcohol_per_week", 0, 200, int)),
        conditions=tuple(conds),
        family_history_early_heart_disease=bool(h.get("family_history_early_heart_disease", False)),
    )
    return applicant, cover, health


class Sandbox:
    def __init__(self, ledger_path: str | None = None, today: str | None = None):
        self.company = Orchestrator(ledger=Ledger(ledger_path), today=today)
        self.lock = threading.Lock()
        self.n = 0
        self.last_run: Ledger | None = None

    def case_view(self, case_id: str) -> dict[str, Any]:
        case = self.company.cases.get(case_id)
        if case is None:
            raise KeyError(case_id)
        d = case.to_dict()
        d["explanation"] = explain_case(self.company.ledger.for_case(case_id))
        if case.pending_gate:
            g = GATES[case.pending_gate]
            d["gate"] = {"name": g.name, "signer_role": g.signer_role, "why": g.why}
        return d

    def about(self) -> dict[str, Any]:
        agents: dict[str, Agent] = self.company.agents
        return {
            "disclaimer": DISCLAIMER,
            "agents": [{"name": a.name, "version": a.version, "owner": a.owner,
                        "implementation": a.implementation} for a in agents.values()],
            "limits": asdict(LIMITS),
            "gates": [asdict(g) for g in GATES.values()],
            "conditions": [code for code, _, _ in CONDITIONS],
        }

    def simulated_review(self, case_id: str) -> dict[str, Any]:
        """Let the default simulated reviewer sign a waiting gate, so nobody has to
        wait for a real person. It signs as the agent proposed and is recorded as
        `simulated_human` in the ledger, never as a person."""
        case = self.company.cases.get(case_id)
        if case is None:
            raise KeyError(case_id)
        if not case.pending_gate:
            raise ReviewError(f"case {case_id} is not waiting for a human")
        gate = GATES[case.pending_gate]
        uw = case.artefacts.get("underwriting") or {}
        approve, rm = True, None
        if gate.name == "underwriting_referral":
            rm = uw.get("rating_multiplier")
            approve = rm is not None and rm <= LIMITS.max_rating_multiplier
            rm = rm if approve else None
        self.company.review(case_id, reviewer=f"Simulated {gate.signer_role}", role=gate.signer_role,
                            approve=approve, note=SIMULATED_NOTE, rating_multiplier=rm,
                            actor_type="simulated_human")
        return self.case_view(case_id)

    def run_company(self, body: dict[str, Any]) -> dict[str, Any]:
        """Run the whole company for whole years (real gilt curves, gates A and B) on
        its own ledger, with simulated reviewers at every sign-off gate. Keeps the
        ledger so the visitor can download and verify it."""
        from ..sim.light import run_full
        years = int(_num(body, "years", 1, MAX_SIM["years"], int)) if "years" in body else 1
        per = (int(_num(body, "applicants_per_month", 1, MAX_SIM["applicants_per_month"], int))
               if "applicants_per_month" in body else 30)
        seed = int(_num(body, "seed", 0, 10**9, int)) if "seed" in body else 1
        scale = _num(body, "mortality_scale", 0.1, 100) if "mortality_scale" in body else 1.0
        company, summary = run_full(years=years, applicants_per_month=per, seed=seed,
                                    mortality_scale=scale, ledger=Ledger(None))
        led = company.orchestrator.ledger
        self.last_run = led
        latest: dict[str, dict[str, Any]] = {}
        for e in led:
            if e["event"] == "agent.decision":
                latest[e["actor"]] = {"agent": e["actor"], "subject": e["case_id"], "seq": e["seq"],
                                      "reasons": e["payload"].get("reasons", []),
                                      "owner": e["payload"].get("owner")}
        return {"latest_by_agent": sorted(latest.values(), key=lambda d: d["seq"]),
                "inputs": {"years": years, "applicants_per_month": per, "seed": seed,
                           "mortality_scale": scale},
                "summary": summary, "monthly": company.monthly,
                "ledger": {"entries": len(led), "head": led.head, "verified": led.verify().ok},
                "command": (f"python -m insurer company --years {years} --applicants-per-month {per} "
                            f"--seed {seed} --mortality-scale {scale:g}")}

    @staticmethod
    def jsonl(ledger: Ledger) -> str:
        """The ledger as a .jsonl file anyone can check with `python -m insurer verify`."""
        return "".join(_canonical(e) + "\n" for e in ledger)

    def sign_all_simulated(self) -> int:
        """Let labelled simulated reviewers sign every waiting gate as the agent proposed,
        so nobody has to be present for the sandbox to keep moving."""
        n = 0
        for item in self.company.pending_reviews():
            g = GATES[item["gate"]]
            uw = item.get("underwriting") or {}
            ok = item["gate"] != "underwriting_referral" or uw.get("rating_multiplier", 1) <= LIMITS.max_rating_multiplier
            self.company.review(item["case_id"], f"Simulated {g.signer_role}", g.signer_role, approve=ok,
                                rating_multiplier=uw.get("rating_multiplier") if item["gate"] == "underwriting_referral" and ok else None,
                                note="simulated", actor_type="simulated_human")
            n += 1
        return n

    def handle(self, method: str, path: str, body: dict[str, Any], query: dict[str, str]):
        with self.lock:
            if method == "GET" and path == "/api/about":
                return 200, self.about()
            if method == "POST" and path == "/api/applications":
                self.n += 1
                case = self.company.submit(*parse_application(body, self.n))
                return 201, self.case_view(case.case_id)
            if method == "POST" and path == "/api/applications/random":
                self.n += 1
                seed = int(body.get("seed", random.randrange(10**9)))
                a, c, h = synthetic_applicant(random.Random(seed), self.n, self.company.today)
                case = self.company.submit(a, c, h)
                return 201, {**self.case_view(case.case_id), "seed": seed}
            m = re.fullmatch(r"/api/cases/(C\d{6})(/accept|/replay)?", path)
            if m:
                cid, action = m.groups()
                if method == "GET" and not action:
                    return 200, self.case_view(cid)
                if method == "POST" and action == "/accept":
                    self.company.accept_quote(cid)
                    return 200, self.case_view(cid)
                if method == "GET" and action == "/replay":
                    return 200, self.company.replay(cid)
            if method == "GET" and path == "/api/reviews":
                return 200, self.company.pending_reviews()
            if method == "POST" and path == "/api/reviews/simulated":
                return 200, {"signed": self.sign_all_simulated()}
            if method == "POST" and path == "/api/simulations":
                return 200, run_simulation(body)
            m = re.fullmatch(r"/api/reviews/(C\d{6})", path)
            if m and method == "POST":
                rm = body.get("rating_multiplier")
                self.company.review(m.group(1), reviewer=_text(body, "reviewer"), role=_text(body, "role"),
                                    approve=bool(body.get("approve")), note=_text(body, "note", maxlen=300),
                                    rating_multiplier=float(rm) if rm not in (None, "") else None)
                return 200, self.case_view(m.group(1))
            m = re.fullmatch(r"/api/reviews/(C\d{6})/simulated", path)
            if m and method == "POST":
                return 200, self.simulated_review(m.group(1))
            if method == "POST" and path == "/api/company/run":
                return 200, self.run_company(body)
            if method == "GET" and path == "/api/ledger":
                cid = query.get("case_id")
                entries = self.company.ledger.for_case(cid) if cid else list(self.company.ledger)[-200:]
                return 200, entries
            if method == "GET" and path == "/api/ledger.jsonl":
                return 200, {"jsonl": self.jsonl(self.company.ledger)}
            if method == "GET" and path == "/api/company/ledger.jsonl":
                if self.last_run is None:
                    raise KeyError("no company run yet")
                return 200, {"jsonl": self.jsonl(self.last_run)}
            if method == "GET" and path == "/api/ledger/verify":
                return 200, asdict(self.company.ledger.verify())
        return 404, {"error": "not found"}


def dispatch(sandbox: Sandbox, method: str, path: str, body: dict[str, Any],
             query: dict[str, str]) -> tuple[int, Any]:
    """Answer one API call. Shared by the local web server and the in-browser
    version of the sandbox, so both behave the same."""
    try:
        return sandbox.handle(method, path, body, query)
    except (BadRequest, ReviewError, ValueError) as e:
        return 400, {"error": str(e)}
    except KeyError as e:
        return 404, {"error": f"not found: {e}"}
    except Halted as e:
        return 503, {"error": str(e)}

def run_simulation(body: dict[str, Any]) -> dict[str, Any]:
    """Run a whole company in memory for a visitor: rules only, simulated reviewers,
    real gilt curves. Bounded so one request stays quick."""
    from ..sim.light import run_full
    years = int(_num(body, "years", 1, MAX_SIM["years"], int)) if "years" in body else 1
    per_month = int(_num(body, "applicants_per_month", 1, MAX_SIM["applicants_per_month"], int)) \
        if "applicants_per_month" in body else 30
    seed = int(_num(body, "seed", 0, 10**9, int)) if "seed" in body else random.randrange(10**9)
    rates = body.get("rates", "historical")
    if rates not in ("historical", "bootstrap"):
        raise BadRequest("rates must be historical or bootstrap")
    rates_start = _text(body, "rates_start", "2016-01", maxlen=7)
    if not re.fullmatch(r"20\d\d-\d\d", rates_start):
        raise BadRequest("rates_start must look like 2016-01")
    basis = body.get("basis", "ons")
    if basis not in ("illustrative", "ons"):
        raise BadRequest("basis must be illustrative or ons")
    company, summary = run_full(years=years, applicants_per_month=per_month, seed=seed, rates=rates,
                                rates_start=rates_start, basis=basis)
    return {"seed": seed, "summary": summary, "monthly": company.monthly, "disclaimer": DISCLAIMER}


def make_handler(sandbox: Sandbox):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: Any, ctype="application/json"):
            data = payload if isinstance(payload, bytes) else json.dumps(payload, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _dispatch(self, method: str):
            path, _, qs = self.path.partition("?")
            if method == "GET" and path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            query = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
            body: dict[str, Any] = {}
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    return self._send(413, {"error": "request too large"})
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self._send(400, {"error": "body must be a JSON object"})
            self._send(*dispatch(sandbox, method, path, body, query))

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def log_message(self, *args):
            pass

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8000, ledger_path: str | None = None) -> None:
    sandbox = Sandbox(ledger_path)
    server = ThreadingHTTPServer((host, port), make_handler(sandbox))
    print(f"Sandbox running at http://{host}:{port}  ({DISCLAIMER})")
    server.serve_forever()
