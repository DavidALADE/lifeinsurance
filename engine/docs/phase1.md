# Phase 1: simulation

Decided 18 Dec 2026: light simulation first, then full.

## Light simulation (this release)

All thirteen agents run the company on census-shaped synthetic customers, month
by month, with fake money.

| Agent | Owner | What it does here | Model step |
| --- | --- | --- | --- |
| Sales and Advice | SMF1 | Product rules, demands and needs | no |
| Medical Intake | SMF23 | Health summary into the vault | no (Phase 2: medical records) |
| Underwriting | SMF23 | Published illustrative manual | no (Phase 2 shadow test) |
| Pricing | SMF20 | Illustrative basis, no sex or area factor | no |
| Onboarding and Policy Admin | SMF24 | ID and sanctions (fake), issues policy | no |
| Customer Service and Complaints | SMF24 | Triage, vulnerability, complaints in 8 weeks | yes: triage and reply |
| Claims | SMF24 | Validates claims, CIDRA-style non-disclosure remedies | yes: letter only, never the decision |
| Investment | CIO | Liability-matched gilts and cash inside the mandate | no |
| Actuarial and Reserving | SMF20 | Reserves, simplified SCR, solvency ratio | no |
| Finance and Reinsurance | SMF2 | Collections, lapses, expenses, 50% quota share | no |
| Risk and Compliance | SMF4, SMF16 | Appetite, complaints, sign-off delays, group outcome gaps | yes, on the checking vendor |
| Regulatory Reporting | SMF2 | Quarterly draft returns with consistency checks | no |
| Internal Audit | SMF5 | Replays a sample of cases, checks ledger entries | yes, on the checking vendor |

Model rules, enforced in code:

- Every agent has a published rule-based version. With no model configured the
  whole company runs on rules, so anyone can run it with no API key.
- A model's answer must match a fixed JSON schema. If it doesn't, or the model
  is unreachable, the agent uses its rules and says so in the ledger.
- A model can add a vulnerability flag or a risk alert, never remove one the
  rules raised. Sign-off gates are opened by code, not by the model.
- Checking agents must use a different vendor from the working agents. David
  chose an open-weights model (18 Dec 2026) so outsiders can run the same
  pinned weights. The company refuses a config that breaks this.
- Every live model answer can be recorded to a cassette; `--replay` re-runs the
  whole company from it, giving the same decisions without calling any model.

## Full simulation

`python -m insurer company --years 5` runs the company for several years with:

- **Deaths from open data**: ONS England life table 2023-25 by age and sex,
  times a deprivation multiplier by IMD decile (ONS life expectancy by decile),
  times NHANES-fitted relative risks for the person's real health, rescaled so
  the English average matches ONS.
- **Markets**: Bank of England gilt spot curves month by month, replayed from
  a start month (default January 2016, through the 2022 rate rise) or
  bootstrapped from historical monthly changes. Gilts are marked to market.
- **Reserving**: reserves discounted on the month's curve, a risk margin, an
  interest-rate capital charge, and actual-versus-expected deaths against the
  pricing basis.
- **A simulated regulator** that reviews every quarterly return against the
  ledger (balance sheet, SCR coverage, claims and complaints reconciliation,
  timeliness, ledger integrity).
- **Gates A and B**, checked from the ledger alone: `python -m insurer gates ledger.jsonl`.

Nobody has to be present: gates are signed by labelled simulated reviewers by
default, and the sandbox has `POST /api/simulations` (bounded to 3 years) and
`POST /api/reviews/simulated` for visitors.

### Pricing basis: the agent proposes, the Chief Actuary signs

Decided by David, 18 Dec 2026. Once a simulated year the Actuarial Agent
compares actual deaths with those the basis expected since the last change and
proposes a new mortality scale, blended by a published credibility weight
(`insurer/agents/actuarial.py`). Nothing changes until a Chief Actuary signs
the `basis_change` gate. Existing policies keep their guaranteed premiums;
new quotes and reserves use the signed basis.

`--basis` picks the starting basis: `ons-buyers` (the default), `ons-standard`, `ons`
(ONS England 2023-25 rates, averaged over sex) or `illustrative` (the Phase 0
Gompertz curve, kept as a stress test).

### Standard-lives basis

Decided by David, 18 Dec 2026, after the public website showed quotes several
times typical UK prices. Population death rates include people an insurer
would rate up, postpone or decline. `insurer/agents/standard_lives.py` runs
the company's own underwriting manual over 60,000 census-shaped applicants,
using only what they declare and the published NHANES hazard ratios and IMD
multipliers. People accepted at standard rates are expected to die at:

| Group | Death rate vs ONS population |
| --- | --- |
| Standard non-smokers | 0.745x |
| Standard smokers | 1.87x |

That gives `selection` 0.89 and `smoker_factor` 2.51 in the rating formula
(stable to 0.002 across seeds). A 30-year-old non-smoker's quote for £250,000
over 25 years falls from £39.63 to £32.59 a month; the smoker's rises from
£70.97 to £81.15, because the old 1.8 smoker factor under-priced smokers.

This closes only part of the gap to market prices (published examples are
about £6.50 to £15). The rest comes from who buys cover and from early-year
selection, which this world model does not yet capture.

### Buyer-mix basis (build plan section 1)

Applicants now look like people who hold life cover in the FCA Financial Lives
2024 survey (older, less deprived), and the standard-lives study is rerun on
them: `ONS-2023-25-BUY`, selection 0.84, the new default. The 30-year-old
non-smoker's quote falls to £30.77. Full study, five-year runs and the gap
that open data cannot close: [pricing-study.md](pricing-study.md).

### What the runs show

Five years, 100 applicants a month, seed 1, gilt curves replayed from January 2016:

| Starting basis | Yearly review | Lowest solvency ratio | Gate B |
| --- | --- | --- | --- |
| Illustrative | none (PR 4) | 1.06x | passes, but only because reserves use the same too-light basis |
| Illustrative | yes | below zero in year 3 | fails |
| ONS 2023-25 | yes | 2.07x | passes |
| ONS 2023-25 standard lives | yes | 1.45x | passes, but dips below the 150% risk appetite |

The illustrative basis assumes about a fifth of ONS death rates. Once the
yearly review starts to correct it, reserves on the existing underpriced
policies rise faster than the £5m starting capital can absorb. Starting from
ONS rates, actual deaths stay between about half and 1.2 times expected and
the company stays solvent throughout.
