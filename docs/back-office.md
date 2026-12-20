# The nightly back office (build plan section 8)

Every night the company runs one more simulated month on its whole book: the synthetic customers the simulation
creates, plus the fictional policies that visitors set up on the website. Nobody starts it and nobody signs it off:
the people in the loop are labelled simulated reviewers, as everywhere else.

## What happens each night

1. **02:07 UTC.** `.github/workflows/nightly.yml` fetches visitors' policies from the live service at
   `GET /api/book/export`.
2. It merges them into the kept book (`book.json` on the `ops-data` branch). The live service deletes visitor
   records after 90 days, but the kept book keeps every policy the company has written.
3. It runs `python -m insurer nightly` on the combined book. Night *n* since launch (18 December 2026) is simulated
   month *n*. Visitors' policies join in the month that matches the night they were set up, and end in the month
   that matches the night they ended on the website (cancelled, lapsed, expired or claimed). The month covers
   premiums (collected by Direct Debit through a simulated bank, reconciled and closed: see [collections.md](collections.md)), arrears and support for customers who miss a premium ([credit-control.md](credit-control.md)), reserves, solvency, investments, the quarterly returns to the simulated regulator, Consumer Duty
   outcome monitoring (risk alerts, including fairness by region) and an internal audit sample.
4. It publishes the results to the `ops-data` branch:
   - `latest.json`: the full report;
   - `history/<date>.json`: each night's report;
   - `nights.json`: one line per night;
   - `agents.json`: what each agent did (decisions so far and this month, how many went to a person, its most common reasons, and its latest decisions with their sign-offs, each pointing to its ledger entry). The Agents view on the How it's run page reads it. Built by `engine/insurer/sim/activity.py`; rerun with `python -m insurer nightly ... --agents agents.json`.
   - `analytics.json` and `analytics.csv`: the monthly dataset behind the Company data page, one row per simulated month (see [analytics.md](analytics.md)).
   The night's full decision ledger is kept as a workflow artifact for 90 days.
5. **03:17 UTC.** The live service checks the night. First it applies fixed rules: the night ran, the ledger
   verifies, solvency is at or above the 150% risk appetite, gate A passes, gate B hasn't failed, the audit sample is
   clean, and the visitor book arrived. Then the independent checker model (Qwen, a different model family from the
   working agents) reads the headline figures and gives its view. The results are public at `GET /api/ops/checks`,
   with the number of clean nights in a row. The target is 14. Straight after, Gemma writes the month's management
   commentary for the Company data page, checked by a number rule and by Qwen (see [analytics.md](analytics.md)).

## What leaves the live service

Only anonymised policy facts:
- dates to the day;
- age next birthday;
- smoker or not;
- occupation class;
- cover, term and premium;
- underwriting outcome;
- how and when the policy ended;
- any claim decision and amount.

Each policy carries a pseudonymous id (`V-` + a salted hash), which can't be turned back into a policy number.
Names, dates of birth, postcodes, email addresses, passcodes, bank details and cancellation reasons never leave.
`gateway/test/book.test.js` checks this.

## Rerun any night yourself

```
git fetch origin ops-data && git worktree add ops origin/ops-data
cd engine && python -m insurer nightly --book ../ops/book.json --today <date>
```

The run uses the same seed every night, so the figures match the published ones. The ledger hashes differ, because
they include clock times. Each published report carries its own exact rerun command (`replay`).

## Gate B on a young book

Gate B needs three simulated years. Until then the nightly report says `not_yet_assessable`, not a pass or a
failure, unless something has already gone wrong (solvency below 100% or a return not accepted). In that case it
says `failed`.

## Known limit

Each night replays every month since launch. That keeps the run simple and exactly reproducible, but it gets
slower as the book ages: about 10 minutes after a year, against a 3-hour limit.
