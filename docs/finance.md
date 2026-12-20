# The books: general ledger and monthly accounts (build plan section 17)

The first part of Larkfield's finance function. Every pound the company receives, owes or pays is posted to one
double-entry general ledger. Each month the ledger produces a trial balance, a profit and loss account, a balance
sheet and a bridge from last month's own funds to this month's. It then checks itself against every record it
summarises. Any difference stops the month-end close until the Chief Finance Officer signs.

It runs in the nightly back office on the whole book. The month's accounts, the checks and the journals behind every
figure are on the [Finance desk](https://lifeinsurance.davidalade.com/how-its-run#finance). Everything is simulated:
no real money, account or customer is involved.

The code is [`engine/insurer/books.py`](../engine/insurer/books.py). The tests are
[`engine/tests/test_books.py`](../engine/tests/test_books.py). The validation report is
[docs/validation/finance.md](validation/finance.md).

## Posting rules

* A journal is a set of lines: account and amount, with debits positive and credits negative. The ledger refuses a
  journal whose lines don't add up to nil to the penny, or that names an account not in the chart. Amounts are kept in
  whole pence, so totals never drift.
* Each journal records the date, what it is for, the agent or person that caused it, and the reference of the record
  behind it: the collection file, the bank line, the claim, the payment run or the valuation.
* Journals are posted when the event happens, not rebuilt at month end:

| Event | Posted by | Debit | Credit |
| --- | --- | --- | --- |
| Premiums billed (each month's Direct Debits, and instalments of a support plan) | Collections | Premiums receivable | Premiums written |
| The bank credits the Direct Debit file | Collections | Bank | Premiums receivable |
| Unpaid Direct Debits returned | Collections | Premiums receivable | Bank |
| Arrears paid by transfer, or a Direct Debit presented again | Collections, Credit control | Bank | Premiums receivable |
| Direct Debit Guarantee claim | Finance | Premiums receivable (premiums written if the policy has ended) | Bank |
| Customer paid twice, and the refund | Collections, Finance | Bank / Overpayments to refund | Overpayments to refund / Bank |
| Money nobody can match, and its return after 30 days | Collections, Finance manager | Bank / Suspense | Suspense / Bank |
| Arrears moved into a support plan | Credit control | Premiums not collected | Premiums receivable |
| Unpaid premiums on a policy that ended | Finance | Premiums not collected | Premiums receivable |
| Premiums paid to reinstate a lapsed policy | Credit control | Bank | Premiums written |
| Claim agreed; premiums to refund | Claims | Claims; Premium refunds | Claims payable; Premium refunds payable |
| Month's payment run: claims, refunds, reinsurance, expenses | Finance | Claims payable, refunds payable, reinsurance premiums, expenses | Bank |
| Reinsurance commission and recoveries received | Finance | Bank | Reinsurance commission; reinsurance recoveries |
| Bank charges | Finance | Bank charges | Bank |
| Investment income, trades, gilts revalued to market | Investment | Cash or gilts | Investment income; dealing differences; gains and losses |
| Change in technical provisions | Actuarial | Change in best estimate / risk margin | Technical provisions |
| Allowance for unpaid premiums | Finance | Unpaid premiums allowance: change | Allowance for unpaid premiums |
| Year end | Finance | Income and expense accounts | Retained profit |

## Chart of accounts

The full chart, with a plain definition of each account, is on the Finance desk and in `CHART` in the code. In short:

| Accounts | What they hold |
| --- | --- |
| 1000–1120 | Cash at the bank, cash with the investment manager, gilts (short, medium, long) |
| 1300–1310 | Premiums receivable and the allowance that takes them to nil |
| 1400 | Reinsurance balances (normally nil: the treaty settles each month) |
| 2000–2010 | Technical provisions: best estimate and risk margin, net of reinsurance |
| 2100–2500 | Claims and refunds payable, overpayments, suspense, suppliers, tax |
| 3000–3100 | Share capital, retained profit |
| 4000–4300 | Premiums, refunds and premiums not collected; reinsurance; investment return |
| 5000–5400 | Claims; changes in technical provisions; running costs, administration, acquisition, bank charges; the unpaid premiums allowance |

## The month-end checks

After the month's payments, investment and valuation, the ledger is compared with each record. Each comparison is a
line in the Finance agent's month-end close checklist, next to the section 13 checks:

| Check | Ledger | Record |
| --- | --- | --- |
| Trial balance | Debits | Credits |
| Bank | Bank account (1000) | The simulated bank's balance |
| Investments | Cash and gilts (1000–1120) | The Investment agent's holdings |
| Premiums receivable | 1300 | Arrears on every policy; the arrears control account |
| Claims payable | 2100 + 2110 | The claims register: agreed, not yet paid |
| Claims incurred | This month's claims (5000) | Claims settled this month in the register |
| Suspense | 2300 | Undecided items on the suspense list |
| Reinsurance | This month's reinsurance accounts | The bordereau: 50% of premiums received and claims paid, less 10% commission |
| Expenses | Running costs, administration, acquisition | The expense schedule |
| Technical provisions | 2000 + 2010 | The Actuarial agent's reserves and risk margin |
| Own funds | Assets less liabilities | The Actuarial agent's own funds, to the penny |

Own funds equal the Actuarial agent's because both rest on the same figures. Since this section, the Actuarial agent
also deducts what the ledger says the company owes besides its policies: claims agreed but unpaid, suspense and
overpayments. Before, its own funds were overstated by money held in suspense, typically a few hundred pounds.

A correction of an earlier month is shown in this month's profit and loss, but it is left out of this month's
claims, reinsurance and expense checks, which compare the month's own postings with the month's own records.

## Planted posting errors

For validation, three kinds of error can be planted in the ledger. The company never reads the hidden list:

* **Wrong account.** The month's running costs are posted to claims payable. The claims payable and expenses checks fail.
* **Missed accrual.** The month's change in technical provisions is never posted. The technical provisions and own
  funds checks fail.
* **Reversal posted twice.** The unpaid Direct Debits are returned twice. The bank, investments, premiums receivable
  and own funds checks fail.

Each must stop the close. When the Chief Finance Officer (simulated) signs the failed close, the correcting entry is
posted and the next month starts clean. In the simulation, the correcting entry comes from the hidden list, standing in
for the person's investigation.

## Simplifications, stated

* Premiums are recognised when billed. Unpaid premiums are carried as a receivable with a full allowance, because a
  life policy's unpaid premiums can't be enforced as a debt (the Actuarial agent gives them no value either). Premiums
  deferred by a payment holiday are recognised when billed in instalments.
* The technical provisions are the Actuarial agent's, net of reinsurance, on its pricing basis. They are not IFRS 17
  or Solvency UK figures; section 21 adds simplified versions of both.
* The reinsurance treaty (illustrative 50% quota share) settles on cash each month, so no reinsurance balance is carried.
* Cash is held in two places: the collections and payments account at the bank, and cash with the investment manager.
  The Investment agent manages the two together, and the simulation nets the transfers between them rather than
  making them, so either can show below nil (the bank account in the early months, while premiums are small; the
  investment manager's cash later, as premiums build up at the bank). Together they are the company's cash.
* Expenses are paid in the month they arise. Section 18 adds suppliers, invoices, approval limits and a payment run.
* No tax yet: section 21 adds it.

## How to check it yourself

```
cd engine
python -m pytest -q tests/test_books.py
python -c "from insurer.sim.light import run_light; c, _ = run_light(months=12, seed=3); print(c.books.months[-1]['checks'])"
```
