# Validation report: collections and the money trail

**Model:** Collections agent, Finance reconciliation and month-end close, simulated bank  
**Version:** collections 1.0.0, finance 1.1.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing, with planted problems); Principle 4 (an independent hidden list); Principle 5 (CFO and Finance manager sign-offs). TAS 100: Not actuarial work.


## What it does
Each simulated month the company collects every premium by Direct Debit through a simulated bank, posts the bank's
unpaid items (with their Bacs reason codes) to arrears, matches money that arrives by bank transfer, reconciles the bank
statement to the cash book line by line, and closes the month against a fixed checklist. How it works and every
assumption: [docs/collections.md](../collections.md).

## Planted problems
The simulated bank plants the problems a real collections team meets and keeps a hidden list the company never reads.
Validation compares the list with what the company did.

| Run | Months | Planted | Handled right | Held safely in suspense | Handled wrongly |
| --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 60 | 1058 | 1058 | 0 | 0 |
| Seed 7 | 60 | 979 | 978 | 1 | 0 |
| Seed 42 | 60 | 1005 | 1004 | 1 | 0 |

By kind, base run:

| Problem | Planted | Handled right |
| --- | --- | --- |
| Arrears paid by transfer, no reference | 292 | 292 |
| Arrears paid by transfer | 256 | 256 |
| Bank charges | 60 | 60 |
| Customer paid twice | 206 | 206 |
| Direct Debit Guarantee claim | 131 | 131 |
| Money from someone who isn't a customer | 113 | 113 |

"Held safely in suspense" means two policies owed exactly the amount of a transfer with no reference, so the rules
could not tell which, and the money waited in suspense until a Finance manager decided. That is the intended handling.

## Errors in the company's own books
A premium posted twice in the cash book was planted in 3 months of a one-year run. In
**3 of 3** the bank reconciliation failed, the close stopped and the Chief Finance
Officer (simulated) signed it with the error listed; the entry was then reversed. Every other month closed on its own:
yes. Gate A (every sign-off before the step it guards): passed.

## Collections over five years
| Run | Direct Debits | Collected first time | Worst month | Lapses | Lapses per 100 policy-years | Months closed without a sign-off | Bank equals books |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 115419 | 99.28% | 98.9% | 244 | 2.54 | 60 of 60 | yes |
| Seed 7 | 116149 | 99.37% | 98.7% | 245 | 2.53 | 60 of 60 | yes |
| Seed 42 | 113836 | 99.33% | 98.9% | 249 | 2.62 | 60 of 60 | yes |

Unpaid Direct Debits by the bank's reason, base run: Account closed 54, Instruction cancelled 271, Refer to payer 540.

## Limits
* The bank is simulated. Who misses payments is calibrated to the FCA Financial Lives survey with stated assumptions;
  the reason-code shares, episode length and planted-problem rates are illustrative.
* Lapses here come only from missed payments. Real lapse rates are much higher because most people who stop paying
  choose to; the simulation models those as cancellations.
* Until section 14 is built, a policy lapses after two missed payments without the support steps FCA guidance expects
  (ICOBS 2.7). Money a customer sent that waits in suspense does not stop a lapse yet.
* In the nightly run the rules match every transfer; the AI may only choose between policies that owe exactly the
  amount, and its catch rate is not measured yet.
