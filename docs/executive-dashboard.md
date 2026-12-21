# Owner's dashboard (build plan section 22)

**Page:** [lifeinsurance.davidalade.com/dashboard.html](https://lifeinsurance.davidalade.com/dashboard.html)
**Data:** [`ops-data/executive.json`](https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/executive.json), written each night by `engine/insurer/executive.py`
**Tests:** `engine/tests/test_executive.py`

The dashboard answers four questions on one screen: is the company safe, growing, treating customers fairly and under control? Eight numbers answer them. Each number is marked **On track**, **Watch** or **Act** by the published thresholds below, never by judgement. Each number also says where it comes from, which senior person owns it, when it was refreshed and how it is checked.

Every number is read from the same monthly rows as the Company data page (`insurer/analytics.py`), so the two cannot disagree. The tests check that each tile equals those rows, and that profit so far this year equals the books.

## The eight numbers

| Number | On track / Watch / Act | Source | Owner |
| --- | --- | --- | --- |
| Solvency ratio, with the capital ladder step | 150% or more / 130% to 150% / below 130% | Actuarial valuation and the Finance team's capital check | Chief Finance Officer (the Chief Actuary calculates it) |
| Own funds, with profit so far this year | No status until the yearly budget (section 20) exists | The books | Chief Finance Officer |
| Policies in force, new this month and ended this month | Full sales / sales halved by the capital ladder / sales stopped | Policy records | Chief Executive |
| Premiums collected first time, with arrears | 98% or more / 96% to 98% / below 96% | Direct debit run and the bank's returns | Chief Finance Officer |
| Deaths against expected, since launch | 0.8 to 1.2 / 1.2 to 1.4 or below 0.7 / above 1.4; judged once 10 deaths were expected | Claims and the pricing basis | Chief Actuary |
| Complaints per 1,000 policies, with the share upheld in the last 12 months | under half upheld / half to three quarters / above three quarters; judged once 10 were closed | Customer service record | Chief Operations |
| Human sign-offs this month | none waiting from an earlier month / – / one or more waiting | Decision record | Chief Executive (each seat owns its own) |
| Controls: Company data checks, books closed, decision record verified, audit findings, risk alerts | all pass, no alerts / a medium alert open / a check failed or a high alert open | Month-end close, internal audit, risk team | Head of Internal Audit and Chief Risk Officer |

**Too early to judge.** Some numbers mean nothing on a small book. A single death or complaint is not a trend, so the deaths and complaints numbers show "Too early to judge" until enough have happened.

## How the company's data works

The page also shows the path data takes from the website to the pages, and a table of every place data is kept: what it holds, how long it is kept, who owns it and how it is checked. Both come from `DATA_PATH` and `DATA_STORES` in `executive.py`, so the page and this description stay the same.

1. **Website.** Visitors apply, change policies, send messages and claim with made-up details.
2. **Website database** (Cloudflare D1). Visitors' records are kept for 90 days, then deleted.
3. **Nightly export** (`GET /api/book/export`). Visitors' policies leave without names, dates of birth, contact or bank details, under a public V- id.
4. **The company's night** (GitHub Actions, 02:07). 16 AI agents run a month for synthetic and visitors' policies. Every decision and sign-off goes into the decision record, a chain of fingerprints that breaks if anything is edited.
5. **Books and valuation.** Double-entry journals, the month-end close, the valuation and the capital check.
6. **Published files** (the `ops-data` branch). These are the night's report, the Company data rows and dictionary, this dashboard's numbers and each agent's decisions.
7. **Pages.** Company data, How it's run and this dashboard read the published files and store nothing.

## Fix included: policies reaching the end of their term

From about 2032, the Company data check "policies in force match the books" would have failed every night. The monthly row counted policies before that month's expiries, and the check counted them after. The row is now taken after the expiries, and a new measure, `expiries`, counts the policies whose term ended. No published figure before the first expiry moves. `engine/tests/test_analytics.py` forces five policies to end in a run's last month and checks that the dataset still agrees with the books.

## Limits

- Statuses use fixed thresholds. Judgement stays with the people who own each number.
- Own funds and profit carry no status until section 20 adds a budget to measure them against.
- The refresh time is the nightly run. The live website's own totals are on the Company data page.
- The automated accessibility check finds one issue, which every page shares: the demo banner sits outside a page landmark. Nothing else is flagged.
