# Evidence pack: an AI-run life insurer

Larkfield Life is a fictional UK life insurer run by AI agents, with people in the loop only where we chose to keep
them. This pack gives the key figures for write-ups, each with its source and how to reproduce it. Figures come from
`python scripts/validate.py` (fixed seeds).

## 1. Pricing
* **£30.77 a month** for a 30-year-old non-smoker, £250,000 over 25 years. Market examples: £6.50 to £15.00. Source: [pricing study](https://github.com/DavidALADE/lifeinsurance/blob/main/engine/docs/pricing-study.md), [report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/pricing.md).
* Built only from open data: ONS life tables, FCA Financial Lives 2024, NHANES, Bank of England gilt curves.
* Over a simulated five years: A/E deaths **0.58** on the starting basis (across three seeds 0.58 to 1.03); lowest solvency **330%** against a 150% appetite (lowest of any run: 173%).
* Limitation: no real claims experience; the gap to market is published, not fudged.

## 2. Underwriting
* **50 of 50** scripted applications decided as the published manual says; the website and engine agree on every one. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/underwriting.md).
* Declines, postponements and health-based price rises are signed by a person before the customer is told (UK GDPR Article 22).
* Outcome rates by sex, age, deprivation and region are checked every month; a gap raises an alert to investigate. This report publishes the five-year table.
* Limitation: not yet compared with experienced underwriters.

## 3. Claims
* **9 of 9** scripted claims as expected. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/claims.md).
* Against eight Financial Ombudsman decisions: whether to pay agrees in **8 of 8**; the full outcome in 6 of 8 by the rules and 8 of 8 with the Claims manager's finding.
* The rules never presume a deliberate misrepresentation; only a person can find it, with reasons.
* Limitation: all eight test decisions went the insurer's way.

## 4. Customer service
* **31 of 32** scripted messages handled as expected; customers who may need extra care: 7 found, 0 missed. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/customer-service.md).
* 0 of 1347 simulated complaints answered late.

## 5. Back office
* Books reconcile **to within a penny**; solvency stays above 100% in every stress run (lowest 188%). [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/reserving.md).
* Every night the company runs one more simulated month on its synthetic book plus visitors' anonymised policies, and publishes the results. [How it works](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/back-office.md).

## 5a. Collections and the money trail
* Five simulated years: **99.28%** of Direct Debits collected first time; the bank equals the books to the penny at every month-end. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/collections.md).
* **1058 of 1058** problems planted by the simulated bank handled as intended (0 wrongly); **3 of 3** errors planted in the books stopped the month-end close until the CFO signed.
* Limitation: a simulated bank; lapses still follow two missed payments until section 14 adds support first.

## 5b. Company data
* 46 measures a month, each with a published definition, built from the decision ledger; the dataset agrees with the books on every check in every run. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/analytics.md).
* The AI's monthly commentary is shown only if every number in it is in the dataset and a second AI agrees: **180 of 180** planted wrong figures caught by the number rule.
* Anyone can recompute the headline figures from the published CSV: `python scripts/recompute_analytics.py`.

## 6. Controls
* **12 of 12** planted errors caught by the automatic checks, second line and internal audit; no false alarm on a clean month. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/checkers.md).
* Every decision is in a hash-chained ledger; anyone can replay it.

## 7. Live AI
* Open-weights models (Google Gemma for work, Alibaba Qwen for checks) on a free allowance: **£0**. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/live-ai.md).
* Free text is treated as data; real-looking personal data is refused; caps and a kill switch hold. 82 of 82 gateway tests pass.

## Known limitations, stated plainly
* Everything is simulated: no real customers, claims or money.
* No expert-scored cases yet; comparisons are with published rules and Ombudsman decisions.
* The capital model is simplified.
* The AI models are smaller than the leading commercial ones; the rules remain the floor.
