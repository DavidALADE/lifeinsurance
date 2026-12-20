# Evidence pack: an AI-run life insurer

Larkfield Life is a fictional UK life insurer run by AI agents, with people in the loop only where we chose to keep
them. This pack gives the key figures for write-ups, each with its source and how to reproduce it. Figures come from
`python scripts/validate.py` (fixed seeds).

## 1. Pricing
* **£30.77 a month** for a 30-year-old non-smoker, £250,000 over 25 years. Market examples: £6.50 to £15.00. Source: [pricing study](https://github.com/DavidALADE/lifeinsurance/blob/main/engine/docs/pricing-study.md), [report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/pricing.md).
* Built only from open data: ONS life tables, FCA Financial Lives 2024, NHANES, Bank of England gilt curves.
* Over a simulated five years: A/E deaths **0.92** on the starting basis (across three seeds 0.5 to 0.92); lowest solvency **328%** against a 150% appetite (lowest of any run: 174%).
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
* 0 of 1350 simulated complaints answered late.

## 5. Back office
* Books reconcile **to within a penny**; solvency stays above 100% in every stress run (lowest 174%). [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/reserving.md).
* Every night the company runs one more simulated month on its synthetic book plus visitors' anonymised policies, and publishes the results. [How it works](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/back-office.md).

## 5a. Collections and the money trail
* Five simulated years: **99.33%** of Direct Debits collected first time; the bank equals the books to the penny at every month-end. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/collections.md).
* **872 of 872** problems planted by the simulated bank handled as intended (0 wrongly); **3 of 3** errors planted in the books stopped the month-end close until the CFO signed.
* Limitation: a simulated bank, with illustrative reason-code shares and planted-problem rates.

## 5a2. Credit control
* No lapse on missed premiums alone (FCA ICOBS 2.7): three letters in a 30-day grace period, support offered, and a second-line check. Five simulated years: **807** arrears cases, **603** saved and **80** lapsed; every lapse confirmed by the second line on its own reading of the ledger (80 of 80). [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/credit-control.md).
* Customers showing signs of difficulty cannot lapse without the Customer care lead's signature. Saved against lapsed is published by age, area deprivation, reason and whether difficulty was shown.
* Ombudsman test set: **5 of 5** published decisions on lapsed life policies treated at least as well by Larkfield's rules.
* Limitation: how simulated customers reply is illustrative, not measured.

## 5b. Company data
* 75 measures a month, each with a published definition, built from the decision ledger; the dataset agrees with the books on every check in every run. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/analytics.md).
* The AI's monthly commentary is shown only if every number in it is in the dataset and a second AI agrees: **180 of 180** planted wrong figures caught by the number rule.
* Anyone can recompute the headline figures from the published CSV: `python scripts/recompute_analytics.py`.

## 5c. The books
* One double-entry ledger for every pound; each month it checks itself against the bank, the policies, the claims register, the investments and the actuarial valuation: **360 of 360** months agree on every check across 6 five-year runs, and own funds equal the Actuarial agent's to the penny. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/finance.md).
* **3 of 3** planted posting errors (wrong account, missed accrual, reversal posted twice) stopped the month-end close until the CFO signed.
* Paying money out: suppliers' invoices checked against contract and budget, approval limits (£5,000 Finance manager, £25,000 CFO), a weekly payment run only to bank details on file. **80 of 80** planted supplier problems handled across three seeds (duplicates, over-contract, no contract, bank-detail fraud); nothing paid to a fraudster.
* Limitation: simplified accounts (premiums when billed, reserves on the actuarial basis, reinsurance settled monthly, no tax yet).

## 5d. Capital, cash and reinsurance
* A capital ladder (150% plan, 130% slow sales and reinsure more, 110% recovery, 100% tell the regulator) acting on a 12-month projection, each move signed by the CFO and the board (simulated): the company acted before solvency fell below 110% in **12 of 12** stress runs across three seeds. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/finance.md#capital-cash-and-reinsurance-section-19).
* With deaths 25% above the basis, solvency now stays at or above **174%** (it fell to 93% before). A yearly reinsurance review compares eight options on cost and capital; the Chief Actuary and the CFO sign the choice.
* **3 of 3** planted shocks (five large claims at once, a gilt crash, a slow reinsurer) got the step the rules call for.

## 6. Controls
* **12 of 12** planted errors caught by the automatic checks, second line and internal audit; no false alarm on a clean month. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/checkers.md).
* Every decision is in a hash-chained ledger; anyone can replay it.

## 7. Live AI
* Open-weights models (Google Gemma for work, Alibaba Qwen for checks) on a free allowance: **£0**. [Report](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/live-ai.md).
* Free text is treated as data; real-looking personal data is refused; caps and a kill switch hold. 85 of 85 gateway tests pass.

## Known limitations, stated plainly
* Everything is simulated: no real customers, claims or money.
* No expert-scored cases yet; comparisons are with published rules and Ombudsman decisions.
* The capital model is simplified.
* The AI models are smaller than the leading commercial ones; the rules remain the floor.
