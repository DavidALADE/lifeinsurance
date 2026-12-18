# Larkfield Life

**A fictional UK life insurer, built as a public demonstration. Not a real company: it is not authorised or regulated, sells nothing and takes no payments.**

Live at https://lifeinsurance.davidalade.com

Larkfield Life looks and behaves like any UK life insurer: you can read about its level term life cover, get a price, apply, set up a policy with its documents, manage or cancel it from your account, and make a claim. Behind it, the company is run by AI agents, with people in the loop only where we deliberately keep them. That operation, its rules and its open data live in the simulation engine in [`engine/`](engine/README.md).

## What's here

| Path | What it is |
| --- | --- |
| `site/` | The customer website: plain HTML, CSS and JavaScript, no build step |
| `site/data/rating-basis.json` | The signed rating basis, exported from the engine (ONS life tables, England, 2023 to 2025, priced for people who buy cover; see [engine/docs/pricing-study.md](engine/docs/pricing-study.md)) |
| `site/js/rating.js` | The price calculation, a direct port of the engine's Pricing agent |
| `engine/` | The simulated company: thirteen AI agents, open data, the signed rating basis, the underwriting manual and the decision ledger. See [engine/README.md](engine/README.md) |
| `scripts/build_basis.py` | Re-exports the rating basis from the engine |
| `tests/` | Checks that every website price equals the engine's price to the penny |
| `gateway/` | The live AI gateway: a Cloudflare Worker running open-weights models (Gemma 4 for staff, Qwen 3 for checkers) within the free allowance, with caps, recordings and a rules fallback. See [gateway/README.md](gateway/README.md) |
| `site/js/servicing.js`, `site/js/customer-service.js` | Policy changes, and customer service and complaints rules, shared with the gateway |
| `site/js/onboarding.js`, `site/js/documents.js` | Setting up a policy (identity check, Direct Debit, trust) and its documents, shared with the gateway |
| `scripts/nightly.py`, `.github/workflows/nightly.yml` | The nightly back office: visitors' policies (anonymised) join the simulated book and the company runs one more month. Results on the `ops-data` branch; see [docs/back-office.md](docs/back-office.md) |
| `site/how-its-run.html`, `scripts/build_how_its_run.py` | The How it's run site for professionals: org chart, model cards, recent decisions with their records and replay, the company dashboard and live AI usage. Linked only from About this demo |
| `site/js/gateway.js` | How the website talks to the gateway; with no gateway it uses the published rules |

## Run it yourself

```
python -m http.server -d site 8000      # then open http://localhost:8000
```

To run the tests you need Python 3.11+ (standard library only) and Node.js:

```
(cd engine && python -m pytest)          # the simulated company
PYTHONPATH=engine:. python -m pytest tests   # website prices and underwriting equal the engine's
```

## Licence

MIT. Life table data: Office for National Statistics, Open Government Licence v3.0.
