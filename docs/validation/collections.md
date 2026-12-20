# Validation report: collections and the money trail

**Model:** Collections agent, Finance reconciliation and month-end close, simulated bank  
**Version:** collections 1.1.0, finance 1.2.0  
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
| Base (seed 1) | 60 | 872 | 871 | 1 | 0 |
| Seed 7 | 60 | 882 | 882 | 0 | 0 |
| Seed 42 | 60 | 876 | 876 | 0 | 0 |

By kind, base run:

| Problem | Planted | Handled right |
| --- | --- | --- |
| Arrears paid by transfer, no reference | 193 | 193 |
| Arrears paid by transfer | 158 | 158 |
| Bank charges | 60 | 60 |
| Customer paid twice | 216 | 216 |
| Direct Debit Guarantee claim | 119 | 119 |
| Money from someone who isn't a customer | 126 | 126 |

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
| Base (seed 1) | 116554 | 99.33% | 98.9% | 79 | 0.81 | 60 of 60 | yes |
| Seed 7 | 117027 | 99.36% | 99.0% | 71 | 0.73 | 60 of 60 | yes |
| Seed 42 | 114862 | 99.35% | 98.8% | 80 | 0.84 | 60 of 60 | yes |

Unpaid Direct Debits by the bank's reason, base run: Account closed 41, Instruction cancelled 243, Refer to payer 566.

## Limits
* The bank is simulated. Who misses payments is calibrated to the FCA Financial Lives survey with stated assumptions;
  the reason-code shares, episode length and planted-problem rates are illustrative.
* Lapses here come only from missed payments. Real lapse rates are much higher because most people who stop paying
  choose to; the simulation models those as cancellations.
* What happens after a payment fails (letters, support, lapse) is credit control: see
  [credit-control.md](credit-control.md). Money waiting in suspense does not on its own stop a lapse.
* In the nightly run the rules match every transfer; the AI may only choose between policies that owe exactly the
  amount, and its catch rate is not measured yet.
