# AI-run life insurer (simulation)

> This engine moved here from an earlier repository (as of its commit `1de5f5b`)
> on 18 December 2026. It is the operation behind the Larkfield Life website in
> this repository. Run commands from this `engine/` folder.

An experiment in running a UK life insurance company with AI agents, where named
humans stay accountable and sign off the decisions the law and good sense say a
person must own.

**This is a simulation.** Every person is fictional, no money moves, and the
underwriting manual and premium basis are illustrative, not actuarial or medical
advice. Do not put real health information into it.

The design is in the [blueprint](docs/blueprint.md). This repo now holds
**Phase 1, the simulation**: all thirteen agents run the company month by
month on census-shaped synthetic customers, with deaths drawn from ONS and
NHANES data, Bank of England gilt curves, a simulated regulator and checks for
phase gates A and B. See [docs/phase1.md](docs/phase1.md).

## Try it online

The public sandbox runs the whole company inside your web browser: nothing to
install, no account, no API key, and nobody needs to be online. Apply as a
fictional person, see every agent's reasoning, sign off decisions yourself or
let the default simulated reviewer do it, run months of trading, replay any
case, and download the ledger to check with `python -m insurer verify`.

It is not published online at the moment. A public "How it's run" site is planned in the
Larkfield Life build plan. Build and open it locally with:

```bash
python scripts/build_site.py --out _site
python -m http.server -d _site 8080   # then open http://localhost:8080
```

## Run the whole company

```bash
# full run: 5 years, real gilt curves from Jan 2016, regulator reviews, gates A and B
python -m insurer company --years 5 --seed 1 --ledger company.jsonl --report report.json
python -m insurer gates company.jsonl

# stress test: start from the old illustrative curve (about a fifth of ONS death rates)
python -m insurer company --years 5 --basis illustrative

# the same with interest rates resampled from history instead of replayed
python -m insurer company --years 5 --rates bootstrap

# light run: a year of trading, 100 applicants a month, rules only, no model calls
python -m insurer company --months 12 --seed 1 --ledger company.jsonl --report report.json
python -m insurer verify company.jsonl

# more deaths, to exercise claims in a short run
python -m insurer company --months 6 --mortality-scale 50

# leave every sign-off gate waiting for a real person instead of simulated reviewers
python -m insurer company --months 1 --no-simulated-humans
```

Nobody has to be present. Simulated reviewers sign gates as the agent proposed
and are recorded in the ledger as `simulated_human`, never as a person. The
solvency ratio is reported as a multiple: 1.5 means own funds are 150% of the
capital requirement.

### Using AI models

Copy `models.example.toml` to `models.toml`, adjust it, and pass `--models models.toml`.
`python -m insurer models --models models.toml` shows which provider serves each agent.
Working agents can use Claude (`pip install ".[anthropic]"`); checking agents use
an open-weights model served with an OpenAI-style API (Ollama, vLLM, llama.cpp).
Every answer is saved to the cassette named in the config, and anyone can re-run
the same company from it without a model or key:

```bash
python -m insurer company --months 12 --seed 1 --replay runs/cassette.jsonl
```

### Where the synthetic people come from

Each applicant starts as a draw from counts built from the ONS Census 2021
public 1% sample for England (region, sex, age band, general health,
occupation). `python scripts/build_census_seed.py --check` rebuilds the table
from the published file and checks it matches. Everything added on top is
illustrative for now; see [insurer/data/README.md](insurer/data/README.md).

## What Phase 0 contains

| Part | Where | What it does |
| --- | --- | --- |
| Case schema | `insurer/schema.py` | Shared data types every agent reads and writes |
| Decision ledger | `insurer/ledger.py` | Append-only, hash-chained log of every step. Anyone can verify nothing was edited |
| Health vault | `insurer/vault.py` | The only store for health data; only Medical Intake may write, only Underwriting and Claims may read, every access logged |
| Limits and gates | `insurer/limits.py` | Hard limits and human sign-off gates, enforced in code |
| Orchestrator | `insurer/orchestrator.py` | Routes cases through agents, opens gates, records reviews, kill switch, replay |
| Agents | `insurer/agents/` | Sales, Medical Intake, Underwriting, Pricing, Onboarding. Rule-based placeholders with the interface model-backed agents will use |
| Synthetic people | `insurer/synth/generator.py` | Seeded generator of fictional applicants and health histories |
| Public sandbox | `insurer/sandbox/` | Web page and JSON API: apply, see why, play the reviewer, replay, verify |

Phase 1 adds the other eight agents (customer service and complaints, claims,
investment, actuarial and reserving, finance and reinsurance, risk and
compliance, regulatory reporting, internal audit), pluggable model providers,
the census-shaped population and the monthly company loop (`insurer/company.py`,
`insurer/sim/`).

## Try it

Needs Python 3.11 or newer. No third-party packages are needed to run it.

```bash
# run 1,000 synthetic applicants through the company and save the ledger
python -m insurer simulate --n 1000 --seed 1 --ledger ledger.jsonl

# check nobody has edited the ledger
python -m insurer verify ledger.jsonl

# start the public sandbox at http://127.0.0.1:8000
python -m insurer sandbox

# run the tests (pip install pytest first)
python -m pytest -q
```

## Testing it yourself

The company is built to be tested from outside, by anyone:

- **Same seed, same result.** `simulate --seed N` always produces the same people and decisions.
- **Replay.** `GET /api/cases/{id}/replay` re-runs a case in a fresh company and checks every agent gives the same answer.
- **Verify.** `python -m insurer verify ledger.jsonl` or `GET /api/ledger/verify` recomputes the hash chain.
- **Explain.** Every case shows each agent's reasons in plain English, with the agent's version and accountable Senior Manager.
- **Break it.** Try odd inputs, the wrong reviewer role, or rating overrides above the limit, and open an issue if something gets through.

### Sandbox API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/about` | Disclaimer, agents and versions, limits, gates |
| POST | `/api/applications` | Apply with your own fictional details |
| POST | `/api/applications/random` | Apply as a random synthetic person (`{"seed": 42}` optional) |
| GET | `/api/cases/{id}` | Case status and plain-English explanation |
| POST | `/api/cases/{id}/accept` | Accept a quote and issue the policy |
| GET | `/api/cases/{id}/replay` | Replay the case and compare |
| GET | `/api/reviews` | Cases waiting for a human |
| POST | `/api/reviews/{id}` | Sign off: `{"reviewer", "role", "approve", "note", "rating_multiplier"}` |
| GET | `/api/ledger?case_id=` | Ledger entries |
| GET | `/api/ledger/verify` | Check the hash chain |
| POST | `/api/reviews/simulated` | Let labelled simulated reviewers sign every waiting gate |
| POST | `/api/simulations` | Run a whole company: `{"years": 1-3, "applicants_per_month": 1-50, "seed", "rates", "rates_start", "basis": "ons"|"illustrative"}` |

## Human sign-off gates

Phase 1 adds `claim_decision` (Claims manager), `complaint_rejection`
(Complaints handler), `vulnerable_customer` (Customer care lead),
`investment_outside_mandate` (Chief Investment Officer) and `regulatory_return`
(Chief Finance Officer). The Phase 0 gates:

| Gate | Signer | Opens when |
| --- | --- | --- |
| `health_based_adverse_decision` | Underwriter | The agent would decline or postpone on health grounds |
| `underwriting_referral` | Underwriter | The case is outside the underwriting manual |
| `large_sum_assured` | Chief Underwriting Officer | Cover above £500,000 |

`vulnerable_customer` and `claim_decision` are defined for later phases.

## Licence

MIT, see [LICENSE](LICENSE). The data sources keep their own terms; see [insurer/data/README.md](insurer/data/README.md).
