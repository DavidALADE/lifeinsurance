# Validation report: the general ledger and monthly accounts

**Model:** Double-entry ledger, sub-ledger checks and the month-end close  
**Version:** engine/insurer/books.py, finance 1.4.0  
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
| Base (seed 1) | 60 | 2955 | 60 | 60 | 60 | 60 |
| Seed 7 | 60 | 2872 | 60 | 60 | 60 | 60 |
| Seed 42 | 60 | 2891 | 60 | 60 | 60 | 60 |
| Deaths +25% | 60 | 2978 | 60 | 60 | 60 | 60 |
| Deaths −20% | 60 | 2901 | 60 | 60 | 60 | 60 |
| Gilt curves from Jan 2021 | 60 | 2919 | 60 | 60 | 60 | 60 |

The checks: trial balance; bank account against the bank statement; cash and gilts against the investment records;
premiums receivable against the arrears on every policy and the arrears control account; claims and refunds owed
against the claims register; claims this month against the register; suspense against the suspense list; reinsurance
against the treaty bordereau; expenses against the expense schedule; technical provisions against the actuarial
valuation; own funds against the Actuarial agent's, to the penny.

Profit by simulated year, base run: 2027 £464,523, 2028 £537,012, 2029 £1,321,077, 2030 £3,627,571, 2031 £4,491,429.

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
