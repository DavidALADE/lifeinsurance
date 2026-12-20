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

## Paying money out (build plan section 18)

The code is [`engine/insurer/payables.py`](../engine/insurer/payables.py), the Payables agent
[`engine/insurer/agents/payables.py`](../engine/insurer/agents/payables.py) and the simulated suppliers
[`engine/insurer/sim/suppliers.py`](../engine/insurer/sim/suppliers.py). The tests are
[`engine/tests/test_payables.py`](../engine/tests/test_payables.py).

**Suppliers and the budget.** Eight fictional suppliers hold contracts that split the published expense formula
(£20,000 a month, £4 per policy a month, £150 per new policy) between them, so the formula stays the size of the
yearly budget:

| Supplier (fictional) | For | Price |
| --- | --- | --- |
| Fernhill Cloud Services | Hosting and software | £7,500 a month |
| Osier House Lettings | Office rent and service charge | £6,000 a month |
| Kestrel Professional Services | Compliance, legal and actuarial support | £6,500 a month |
| Tamar Policy Systems | Policy administration system | £2.60 per policy a month |
| Wyvern Print and Post | Letters printed and posted | £0.90 per policy a month |
| Bacsline Bureau | Direct Debit bureau | £0.50 per policy a month |
| Harbour Lane Marketing | Marketing for new policies | £120 per new policy |
| Clearview Medical Evidence | Medical evidence and identity checks | £30 per new policy |

Monthly fees are invoiced on the first working day; per-policy work at month end. Terms are 30 days.

**Checking an invoice** (Payables agent, published rules, no model):

1. No contract with the supplier: a Finance manager decides, with a recommendation not to pay.
2. Already received (the same number, or the same work for the same period at the same amount): rejected as a duplicate.
3. More than the contract allows (its rate times the quantity, beyond 1% or £1): a Finance manager decides, with a
   recommendation to dispute it. A disputed invoice is replaced by a corrected one from the supplier.
4. Over 105% of the category's budget so far this year: a Finance manager decides.
5. Approval limits: within the contract and budget the agent approves up to £5,000; over £5,000 a Finance manager
   signs; over £25,000 the Chief Finance Officer.

An approved invoice is owed: the ledger posts the expense and the amount owed to suppliers (account 2400).

**The weekly payment run.** Every Friday the Finance agent pays each approved invoice that falls due by the next
Friday, only to the bank details on the contract file. The bank pays it and the cash book records it, one line per
invoice, so the month-end bank reconciliation matches each payment. Segregation of duties: the Payables agent or a
person approves; only the Finance agent releases payment, and it holds any line it approved itself, any line not
approved, or any line not going to the details on file.

**Changing bank details.** A request to pay a supplier somewhere new (by email, in the simulation) is never acted on
by an agent. A Finance manager calls the supplier back on the number already on file, never one given in the
request. Only if the real supplier confirms do the details change. This is the standard defence against mandate fraud.

**Large claims.** A claim payment over £250,000 needs a second Claims person (a Senior claims handler) after the
Claims manager, and the two must be different people. A claim waiting for a signature is reserved at the amount
proposed, net of reinsurance, so own funds never count money that is about to be paid out.

**Planted problems.** The simulated suppliers plant duplicate invoices, invoices over contract, invoices from
businesses with no contract, and requests to change bank details (most fraudulent, a few genuine). The company never
reads the hidden list; validation compares it with what was done, and counts any payment made to a fraudster's details.

**Checks added to the month-end close.** The amount owed to suppliers in the ledger agrees with the approved, unpaid
invoices; the month's expenses agree with the invoices approved in the month.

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
* Expenses are recognised when an invoice is approved, not when the work is done. In the simulation people sign
  within the month, so the difference is small.
* The suppliers' planted problem rates are illustrative, not measured.
* No tax yet: section 21 adds it.

## How to check it yourself

```
cd engine
python -m pytest -q tests/test_books.py
python -c "from insurer.sim.light import run_light; c, _ = run_light(months=12, seed=3); print(c.books.months[-1]['checks'])"
```
