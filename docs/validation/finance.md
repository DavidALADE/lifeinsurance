# Validation report: the general ledger and monthly accounts

**Model:** Double-entry ledger, sub-ledger checks and the month-end close  
**Version:** engine/insurer/books.py, finance 1.5.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing: every month against every record, planted posting errors); Principle 4 (independent records: the bank, the claims register, the actuarial valuation); Principle 5 (the CFO signs a failed close). TAS 100: Data (the ledger agrees with its sources); Communication (every figure traced to its journals).


## What it does
Every pound the company receives, owes or pays is posted to one double-entry ledger as a balanced journal; a journal
that doesn't balance to the penny is refused. Each month the ledger produces a trial balance, a profit and loss account,
a balance sheet and a bridge from last month's own funds to this month's, and checks itself against every record it
summarises. Any difference stops the month-end close. How it works, the chart of accounts and every simplification:
[docs/finance.md](../finance.md).

## Every month, every run
| Run | Months | Journals | Every check agrees | Trial balance balances | Bridge adds up | Own funds equal the Actuarial agent's |
| --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 60 | 2958 | 60 | 60 | 60 | 60 |
| Seed 7 | 60 | 2872 | 60 | 60 | 60 | 60 |
| Seed 42 | 60 | 2891 | 60 | 60 | 60 | 60 |
| Deaths +25% | 60 | 2840 | 60 | 60 | 60 | 60 |
| Deaths −20% | 60 | 2903 | 60 | 60 | 60 | 60 |
| Gilt curves from Jan 2021 | 60 | 2919 | 60 | 60 | 60 | 60 |

The checks: trial balance; bank account against the bank statement; cash and gilts against the investment records;
premiums receivable against the arrears on every policy and the arrears control account; claims and refunds owed
against the claims register; claims this month against the register; suspense against the suspense list; reinsurance
against the treaty bordereau; expenses against the expense schedule; technical provisions against the actuarial
valuation; own funds against the Actuarial agent's, to the penny.

Profit by simulated year, base run: 2027 £464,523, 2028 £536,258, 2029 £1,000,021, 2030 £2,126,964, 2031 £2,495,955.

## Planted posting errors
One error of each kind was planted in a one-year run (seed 3). The company never reads the hidden list.

| Month | Error | Stopped the close | Checks that failed | Corrected |
| --- | --- | --- | --- | --- |
| 2027-03 | Running costs posted to claims payable (wrong account) | yes | claims payable, expenses | 2027-04-01 |
| 2027-07 | Month's change in technical provisions never posted (missed accrual) | yes | technical provisions, own funds | 2027-08-01 |
| 2027-11 | Unpaid Direct Debits returned, posted twice (reversal posted twice) | yes | bank, investments, premiums receivable, arrears control, own funds | 2027-12-01 |

**3 of 3** stopped the close until the Chief Finance Officer (simulated) signed. The
correcting entry then went in, and every other month agreed on its own: yes.
Gate A (every sign-off before the step it guards): passed. Ledger tests: 8 passed.

## Limits
* Premiums are recognised when billed; unpaid premiums carry a full allowance. The reserves are the Actuarial agent's,
  net of reinsurance, not an accounting standard's (section 21 adds simplified IFRS 17 accounts).
* The reinsurance treaty settles on cash each month, so no reinsurance balance is carried.
* Cash sits in two accounts (the bank and the investment manager) and the simulation nets the transfers between
  them, so either can show below nil; together they are the company's cash.
* The correcting entry for a planted error comes from the hidden list, standing in for the person's investigation.
* No tax yet (section 21).

## Paying money out (section 18)
Eight fictional suppliers' contracts split the published expense formula; the Payables agent checks each invoice
against the contract and the budget, approval limits send larger ones to a Finance manager (over £5,000) or the CFO
(over £25,000), and the Finance agent pays what falls due each Friday, only to the bank details on file. How it works:
[docs/finance.md](../finance.md#paying-money-out-build-plan-section-18).

| Run | Invoices | Approved by the agent | Signed by a person | Payment runs | Approved and paid by the same agent | Paid to a fraudster |
| --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 500 | 209 | 279 | 68 | 0 | 0 |
| Seed 7 | 501 | 199 | 296 | 68 | 0 | 0 |
| Seed 42 | 504 | 209 | 280 | 68 | 0 | 0 |

Planted problems (the suppliers' hidden list):

| Run | Planted | Handled right | Duplicates | Over contract | No contract | Bank details (fraud) |
| --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 24 | 24 | 12/12 | 5/5 | 3/3 | 4/4 |
| Seed 7 | 26 | 26 | 6/6 | 10/10 | 5/5 | 5/5 |
| Seed 42 | 30 | 30 | 15/15 | 7/7 | 2/2 | 6/6 |

Yearly expenses against the formula (approved invoices against the budget), base run:

| Year | Budget (formula) | Approved | Difference |
| --- | --- | --- | --- |
| 2027 | £388,084 | £388,084 | 0.0% |
| 2028 | £422,424 | £422,424 | 0.0% |
| 2029 | £456,714 | £456,714 | 0.0% |
| 2030 | £493,718 | £485,913 | -1.6% |
| 2031 | £521,582 | £529,387 | 1.5% |

Largest yearly difference in any run: 1.6% (target: within 5%).
Differences come from a disputed invoice whose corrected copy arrives in the next year.

Claims over £250,000 signed twice (Claims manager, then a Senior claims handler), base run:
13. A test checks the two signers are different people.

## Capital, cash and reinsurance (section 19)
Each month the Finance agent projects the solvency ratio 12 months ahead under four bands and acts on the worse of
today and the projection: a capital plan below 150%, slower sales and more reinsurance below 130%, the recovery plan
below 110%, and the regulator told the same day below 100%. Each move is signed by the CFO and then the board
(simulated). How it works: [docs/finance.md](../finance.md#capital-cash-and-reinsurance-build-plan-section-19).

**Done when: in every stress run under three seeds the company acts before solvency falls below 110%, or the report
shows why it couldn't.** 12 of 12 runs: met.
The "deaths 25% higher" runs: lowest solvency 174%, 314%, 354% (target: above 100%; it fell to 93% before this section).

| Run | Lowest solvency | Months below 150% | Below 110% | First warned (projection below 130%) | Moves on the ladder | Capital raised | Regulator told | Gate B |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 328% | 0 | 0 | never | none | £0 | 0 | passed |
| Seed 7 | 468% | 0 | 0 | never | none | £0 | 0 | passed |
| Seed 42 | 376% | 0 | 0 | never | none | £0 | 0 | passed |
| Deaths +25% | 174% | 0 | 0 | 2028-02 | 2028-02 to capital plan; 2028-03 to slow new business, reinsure more; 2028-08 to within appetite | £0 | 0 | passed |
| Deaths −20% | 335% | 0 | 0 | never | none | £0 | 0 | passed |
| Gilt curves from Jan 2021 | 345% | 0 | 0 | never | 2028-10 to capital plan; 2029-01 to within appetite | £0 | 0 | passed |
| Deaths +25%, seed 7 | 314% | 0 | 0 | 2031-04 | 2031-04 to capital plan; 2031-05 to slow new business, reinsure more; 2032-01 to within appetite | £0 | 0 | passed |
| Deaths −20%, seed 7 | 450% | 0 | 0 | never | none | £0 | 0 | passed |
| Gilt curves from Jan 2021, seed 7 | 396% | 0 | 0 | never | none | £0 | 0 | passed |
| Deaths +25%, seed 42 | 354% | 0 | 0 | never | none | £0 | 0 | passed |
| Deaths −20%, seed 42 | 466% | 0 | 0 | never | none | £0 | 0 | passed |
| Gilt curves from Jan 2021, seed 42 | 226% | 0 | 0 | 2028-09 | 2028-10 to slow new business, reinsure more; 2029-05 to within appetite | £0 | 0 | passed |

The yearly reinsurance review, base run (the cheapest of 8 options whose base band stays at
150% or more and whose deaths +25% and gilt-shock bands stay at 110% or more for 12 months; the treaty in force is
kept if it qualifies within 10% of the cheapest; signed by the Chief Actuary and then the CFO). Each year's full option
table, with cost and capital effect, is on How it's run.

| Year | Chosen | Changed | Cost a year |
| --- | --- | --- | --- |
| 2028 | ILLUSTRATIVE-QS-50 | No | £540,365 |
| 2029 | ILLUSTRATIVE-QS-60+SURPLUS-500K | Yes | £1,334,842 |
| 2030 | ILLUSTRATIVE-QS-80 | Yes | £2,517,473 |
| 2031 | ILLUSTRATIVE-QS-80 | No | £3,618,248 |
| 2032 | ILLUSTRATIVE-QS-60+SURPLUS-500K | Yes | £3,608,050 |

Cash: three months of expected net claims and costs, plus claims owed, held in cash every month in 60 of 60 months (base run).

Planted shocks (base run with shocks planted, seed 1): the step the published rules call for, given the ratio and
the projection that month, against what the Finance agent proposed.

| Shock | Month | Ratio | Projected lowest | Rules call for | Proposed | Right step | Cash covers 3 months |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Reinsurer pays 3 months late | 2028-05 | 495% | 340% | within appetite | no move | Yes | Yes |
| Five largest policies die | 2028-06 | 270% | 8% | slow new business, reinsure more | slow new business, reinsure more | Yes | No (topped up next month) |
| Gilt yields up 2 points | 2029-09 | 236% | 239% | within appetite | no move | Yes | Yes |

Simplifications: the projection uses the recent trend in own funds and growth in the SCR, not a full model of each
future month; the treaty terms are illustrative; a change of treaty moves reserves at the company's own valuation
(reserves are floored at nil per policy, so often nothing moves); raising capital is a simulated payment by the owners.
