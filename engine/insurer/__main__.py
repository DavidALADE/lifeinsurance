"""Command line: python -m insurer {simulate,company,nightly,gates,models,sandbox,verify}"""

from __future__ import annotations

import argparse
import json
from collections import Counter

from .ledger import Ledger, verify_file
from .models.config import ModelConfig
from .orchestrator import Orchestrator
from .synth.generator import population


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="insurer", description="AI-run life insurer, Phase 0 simulation")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("simulate", help="run synthetic applicants through the company")
    s.add_argument("--n", type=int, default=100)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--today", default="2027-01-01")
    s.add_argument("--ledger", help="write the ledger to this .jsonl file")

    c = sub.add_parser("company", help="run the whole company month by month (light simulation)")
    c.add_argument("--years", type=int, help="full run: this many years with real gilt curves, "
                   "a simulated regulator and gate checks")
    c.add_argument("--months", type=int, default=12, help="light run length when --years is not given")
    c.add_argument("--rates", choices=["historical", "bootstrap"], default="historical",
                   help="with --years: replay Bank of England curves from --rates-start, or resample their changes")
    c.add_argument("--rates-start", default="2016-01")
    c.add_argument("--basis", choices=["illustrative", "ons", "ons-standard", "ons-buyers"], default="ons-buyers",
                   help="starting pricing basis; the Actuarial Agent proposes yearly updates either way")
    c.add_argument("--applicants-per-month", type=int, default=100)
    c.add_argument("--applicants", choices=["buyers", "census"], default="buyers",
                   help="who applies: people shaped like UK life-cover holders (FCA Financial Lives 2024) or the whole population")
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--start", default="2027-01-01")
    c.add_argument("--mortality-scale", type=float, default=1.0,
                   help="multiply death rates, to see more claims in a short run")
    c.add_argument("--models", help="model config (TOML); default: rules only, no model calls")
    c.add_argument("--replay", help="answer every model call from this recorded cassette instead")
    c.add_argument("--no-simulated-humans", action="store_true",
                   help="leave every sign-off gate waiting instead of simulated reviewers signing")
    c.add_argument("--ledger", help="write the ledger to this .jsonl file")
    c.add_argument("--report", help="write the monthly report to this .json file")

    g = sub.add_parser("gates", help="check phase gates A and B from a ledger file")
    g.add_argument("ledger")
    g.add_argument("--min-years", type=int, default=3)

    m = sub.add_parser("models", help="show which provider serves each agent and check vendor independence")
    m.add_argument("--models")

    b = sub.add_parser("sandbox", help="start the public sandbox web server")
    b.add_argument("--host", default="127.0.0.1")
    b.add_argument("--port", type=int, default=8000)
    b.add_argument("--ledger")

    n = sub.add_parser("nightly", help="one night of the back office on the synthetic book plus visitors' policies")
    n.add_argument("--book", help="anonymised visitor book (JSON list, or {policies: [...]}); default none")
    n.add_argument("--launch", default="2026-12-18", help="date of the first night")
    n.add_argument("--today", required=True, help="date of this night (YYYY-MM-DD)")
    n.add_argument("--seed", type=int, default=1)
    n.add_argument("--applicants-per-month", type=int, default=50)
    n.add_argument("--ledger", default="nightly-ledger.jsonl")
    n.add_argument("--out", help="write the night's report (JSON) here")
    n.add_argument("--agents", help="write what each agent did (JSON) here, as published in ops-data/agents.json")
    sub.add_parser("team-check", help="check the Collections and Credit control team: scripted cases, planted errors, reruns")
    v = sub.add_parser("verify", help="check a ledger file's hash chain")
    v.add_argument("ledger")

    args = p.parse_args(argv)
    if args.cmd == "simulate":
        company = Orchestrator(ledger=Ledger(args.ledger), today=args.today)
        for applicant, cover, health in population(args.n, args.seed, args.today):
            case = company.submit(applicant, cover, health)
            if case.status.value == "quoted":
                company.accept_quote(case.case_id)
        summary = {
            "applicants": args.n,
            "seed": args.seed,
            "outcomes": dict(Counter(c.status.value for c in company.cases.values())),
            "waiting_for_humans": dict(Counter(c.pending_gate for c in company.cases.values() if c.pending_gate)),
            "ledger": {"entries": len(company.ledger), "verified": company.ledger.verify().ok,
                       "head": company.ledger.head},
        }
        print(json.dumps(summary, indent=2))
    elif args.cmd == "company":
        from .sim.light import run_full, run_light
        models = ModelConfig.replay(args.replay) if args.replay else ModelConfig.load(args.models)
        common = dict(applicants_per_month=args.applicants_per_month, seed=args.seed, start=args.start,
                      models=models, ledger=Ledger(args.ledger), humans=not args.no_simulated_humans,
                      mortality_scale=args.mortality_scale, basis=args.basis, applicants=args.applicants)
        if args.years:
            company, summary = run_full(years=args.years, rates=args.rates, rates_start=args.rates_start, **common)
        else:
            company, summary = run_light(months=args.months, **common)
        if args.report:
            with open(args.report, "w") as f:
                json.dump({"summary": summary, "monthly": company.monthly}, f, indent=2)
        print(json.dumps(summary, indent=2))
    elif args.cmd == "gates":
        from .gates import gate_a, gate_b
        with open(args.ledger) as f:
            entries = [json.loads(line) for line in f if line.strip()]
        result = {"ledger_verified": verify_file(args.ledger).ok, "A": gate_a(entries),
                  "B": gate_b(entries, min_years=args.min_years)}
        print(json.dumps(result, indent=2))
        return 0 if result["ledger_verified"] and result["A"]["passed"] and result["B"]["passed"] else 1
    elif args.cmd == "models":
        print(json.dumps(ModelConfig.load(args.models).describe(), indent=2))
    elif args.cmd == "sandbox":
        from .sandbox.server import serve
        serve(args.host, args.port, args.ledger)
    elif args.cmd == "nightly":
        from .sim.nightly import run_nightly
        policies = []
        if args.book:
            with open(args.book) as f:
                data = json.load(f)
            policies = data["policies"] if isinstance(data, dict) else data
        report = run_nightly(policies, args.launch, args.today, seed=args.seed,
                             applicants_per_month=args.applicants_per_month, ledger=Ledger(args.ledger))
        if args.out:
            with open(args.out, "w") as f:
                json.dump(report, f, indent=2)
        if args.agents:
            from .sim.activity import agent_activity
            with open(args.agents, "w") as f:
                json.dump({"night": report["night"], "date": report["date"],
                           **agent_activity(Ledger(args.ledger))}, f, separators=(",", ":"))
        g = report["summary"]["gates"]
        print(json.dumps({"night": report["night"], "simulated_month": report["simulated_month"],
                          "book": report["book"], "solvency_ratio": report["solvency_ratio"],
                          "gate_a": g["A"]["passed"], "gate_b": g["B"]["status"]}, indent=2))
        return 0 if g["A"]["passed"] and g["B"]["status"] != "failed" else 1
    elif args.cmd == "team-check":
        from .team_check import main as team_check
        return team_check()
    elif args.cmd == "verify":
        r = verify_file(args.ledger)
        print(f"{'OK' if r.ok else 'FAILED'}: {r.entries} entries" + (f" ({r.error})" if r.error else ""))
        return 0 if r.ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
