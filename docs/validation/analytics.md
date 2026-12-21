# Validation report: company data and analytics

**Model:** Monthly dataset, reconciliation and the commentary number rule  
**Version:** engine/insurer/analytics.py  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing: reconciliation to the books, planted wrong numbers); Principle 4 (an independent checker model); Principle 5 (rules fallback). TAS 100: Data (definitions, reconciliation); Communication (figures traceable to their source).


## What it does
Each night the engine builds one row per simulated month and 76 measures, straight from the
decision ledger, with a published definition for each. The Company data page draws it, and a short commentary on the
month is written by Gemma and checked before it is shown. How it works: [docs/analytics.md](../analytics.md).

## The dataset agrees with the books
| Run | Months | Reconciliation checks passed | CSV recomputes the totals |
| --- | --- | --- | --- |
| Base (seed 1) | 60 | 7 of 7 | yes |
| Seed 7 | 60 | 7 of 7 | yes |
| Seed 42 | 60 | 7 of 7 | yes |

The checks: a row for every month; applications equal the cases received; premiums equal the Finance agent's journals;
claims equal the claims register; policies in force equal the book; decisions and sign-offs equal the ledger.
`scripts/recompute_analytics.py` adds the CSV's columns up with only Python's standard library.

## The commentary number rule
Every number in a commentary must be a figure in the dataset. For each month of each run, the rules-written
commentary was checked, then one wrong figure was planted in it: a real measure for that month moved by 3% to 30%.

| Run | Months | Rules commentary passed | Wrong figures planted | Caught |
| --- | --- | --- | --- | --- |
| Base (seed 1) | 60 | 60 | 60 | 60 |
| Seed 7 | 60 | 60 | 60 | 60 |
| Seed 42 | 60 | 60 | 60 | 60 |

A planted figure can slip through only if it happens to equal another figure in the same two months. The rule then
lets it pass, and the independent checker model (Qwen) is the second line. Gateway tests: a draft with a number not in
the dataset never reaches the checker, and the rules commentary is shown instead.

## Limits
* The rule checks numbers, not words: a draft can still mislead with correct numbers. That is the checker's job, and its
  catch rate on misleading drafts is not measured yet.
* The five-year view on the page uses 50 applicants a month, as the nightly run does; the other reports here use 100.
