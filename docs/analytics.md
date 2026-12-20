# Company data and analytics (build plan section 16)

The Company data page (`site/analytics.html`, live at lifeinsurance.davidalade.com/analytics.html) shows how Larkfield
Life is doing month by month, explains every measure, and lets anyone download and recompute the figures.

## Where the numbers come from

1. **The monthly dataset.** Each night (`.github/workflows/nightly.yml`) the engine replays the company from launch
   and `engine/insurer/analytics.py` builds one row per simulated month from the hash-chained decision ledger and the
   month's published figures. `MEASURES` in that file is the data dictionary: each measure's label, unit, definition
   and source. The night publishes `analytics.json` (rows, dictionary, totals, reconciliation, a rules-written
   commentary) and `analytics.csv` (the rows) to the `ops-data` branch.
2. **The five-year view.** The nightly company has lived only as many months as there have been nights since launch.
   `scripts/build_analytics_projection.py` runs the same company (seed 1, 50 applicants a month, historical gilt curves
   from 2016) for five years, and again under seeds 7 and 42. The page draws the five-year run as a thin line and the
   range across the three seeds as a band. The result is `site/data/analytics-projection.json`; regenerate it after
   any change to the engine. `tests/test_analytics_matches_engine.py` checks that its first months are the nightly
   company's own months.
3. **The live website.** `GET /api/analytics` on the gateway gives what visitors did on the website as daily totals
   for the last 90 days: applications and outcomes, policies issued, messages and complaints, claims, endings,
   decisions by source (AI, rules, recording) and AI usage. It holds no names, ids or message text. The page uses no
   cookies and no outside analytics tools.

## Checks

* **The dataset agrees with the books.** `reconcile()` checks every night that the dataset has a row per month and
  that its totals equal the applications received, the Finance agent's premium journals, the claims register, the
  policies in force, and the decisions and sign-offs in the ledger. A failure makes the night fail
  (`nights.json` records `analytics_agrees_with_books`).
* **Anyone can recompute it.** `python scripts/recompute_analytics.py` downloads the CSV, adds the columns up with only
  Python's standard library, and compares the answers with the published totals.
* **Reproducible.** The same seed gives the same figures (`engine/tests/test_analytics.py`).

## The monthly commentary

At 03:17 UTC, after the nightly checks, the gateway (`gateway/src/analytics.js`) gives Gemma the latest two months and
the period totals, and asks for 60 to 120 words for the board. Two checks stand between the draft and the page:

1. **A number rule.** Every number in the draft must be a figure in the last two months of the dataset (in any
   sensible rounding), a month label, or a fixed reference point (the 1.5 solvency floor, "per 1,000", "per 100"). The
   rule is the same in the engine and the gateway, and a test compares them.
2. **The independent checker.** Qwen, from a different model family, reads the draft beside the figures and says
   whether it is faithful: no wrong numbers, no unsupported claims, nothing misleading by omission.

If either check fails, or live AI is off or over its free allowance, the page shows the commentary the published rules
wrote, and says why. A rejected draft is kept and shown, so anyone can see what was stopped. Cost: two model calls a
night within the free allowance, £0.

## People in the loop

None are needed to run it. Changing what a published measure means is a business decision, so a change to
`engine/insurer/analytics.py` goes to David under the change reviewer (section 12).
