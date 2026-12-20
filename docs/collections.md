# Collections and the money trail (build plan section 13)

Larkfield's first full back-office team. Each simulated month it collects every premium, finds out where every pound
went, reconciles the bank account to the books and closes the month. It runs in the nightly back office on the whole
book (synthetic customers plus visitors' anonymised policies), and its results are on the
[Collections desk](https://lifeinsurance.davidalade.com/how-its-run#collections).

Everything is simulated, including the bank. No real account, payment or customer is involved.

## The month, step by step

1. **Collection run** (Collections agent, rules). Every in-force policy with a live Direct Debit instruction is put in
   the month's file and collected on the first working day. A policy whose instruction was cancelled, or whose account
   closed, can't be collected and goes straight to arrears. If a premium changes, the customer is told at least
   10 working days before, as the [Direct Debit Guarantee](https://www.directdebit.co.uk/direct-debit-explained/direct-debit-guarantee/)
   requires.
2. **The bank answers.** The whole file is credited, then each premium the customer's bank couldn't pay is debited back
   with its [Bacs reason code](https://www.accesspaysuite.com/blog/arudd-reason-codes/): 0 refer to payer, 1 instruction
   cancelled, B account closed (2, payer deceased, exists but deaths go to claims first in the simulation). Each unpaid
   premium becomes arrears on the policy and in the arrears control account.
3. **Other money** arrives or leaves the way it does at a real insurer. These are the planted problems:

   | Problem | What the team should do |
   | --- | --- |
   | A customer pays their arrears by bank transfer, with or without a reference | Match it to the policy and clear the arrears |
   | A customer pays a premium twice | Refund the customer the same month |
   | Money from someone who isn't a customer | Hold it in suspense; after 30 days a Finance manager decides |
   | A Direct Debit Guarantee claim (the customer's bank takes a premium back) | Reverse the premium; it's owed again |
   | Bank charges | Post them as an expense |

4. **Reconciliation** (Finance agent, rules). Every bank line is matched one for one with the cash book by type,
   reference and amount. Lines the rules recognise get their entries. Transfers go to the Collections agent, which
   matches them by reference, or, without one, only when exactly one policy owes exactly that amount. If two policies
   owe the same amount, an AI model may pick between them (never anything else), or the money waits in suspense.
5. **The month's journal** (Finance). Unpaid premiums go to the Credit control team (section 14,
   [credit-control.md](credit-control.md)): letters, support, and a lapse only at the end of a 30-day grace period
   with the record complete. Any arrears on a policy that has ended are written off, because unpaid life premiums are
   not a debt. The company's own
   payments (claims, refunds, reinsurance, expenses) go to the bank and the books.
6. **Month-end close** (Finance, rules). A fixed checklist:

   | Check | Passes when |
   | --- | --- |
   | Collections posted | Every Direct Debit's result is in the books |
   | Bank reconciled | Nothing is unexplained and the bank equals the books to the penny |
   | Arrears agree | The policies' arrears add up to the arrears control account |
   | Suspense reviewed | Nothing has waited over 30 days without going to a person |
   | Reinsurance on cash | The reinsurer's share is on premiums actually received |
   | Journal balances | The month's journal equals the money that moved through the bank |

   If every check passes, the books close themselves. If any fails, they stay open until the Chief Finance Officer
   signs, and any entry in the books with nothing behind it at the bank is reversed.

## People in the loop, by choice

| Who | When | Why |
| --- | --- | --- |
| Chief Finance Officer | A month whose close fails any check | The books never close with a difference nobody has explained |
| Finance manager | Money in suspense for 30 days | Someone's money is sent back, or kept while we look further |

In the demo both are labelled simulated reviewers. The Direct Debit Guarantee requires refunds to be immediate, so
those need no person.

## Who misses payments: the calibration

| Figure | Value | Source |
| --- | --- | --- |
| UK adults who missed a bill or credit payment in 6 months | 11% | [FCA Financial Lives, cost of living recontact, Jan 2024](https://www.fca.org.uk/publication/financial-lives/financial-lives-cost-of-living-jan-2024-recontact-survey-findings.pdf) |
| Renters who missed any bill, and who missed rent | 26%, 7.2% | Same |
| Mortgage holders who missed any bill, and who missed the mortgage | 5%, 1.7% | Same |
| Not coping financially, most and least deprived areas | 48%, 17% | Same |
| "Refer to payer" and "instruction cancelled" share of unpaid Direct Debits | 90 to 95% | [Access PaySuite](https://www.accesspaysuite.com/blog/arudd-unpaid-direct-debit-reason-code-1/) |

How they're used (engine/insurer/sim/bank.py):

* People protect some bills: renters missed rent at 0.28 times the rate they missed any bill, mortgage holders their
  mortgage at 0.34 times. **Assumption:** a life premium is protected like these, at 0.3.
* **Assumption:** missing bills follows the same gradient across deprivation as not coping (2.8 times as likely in the
  most deprived tenth as the least), with the average held at 11%.
* So the chance a difficulty episode starts in a month is 1 − (1 − 0.3 × q)^(1/6), where q is the six-month rate for
  the person's deprivation decile.
* **Illustrative:** an episode lasts three months on average, and each collection in it fails four times in five.
  Unpaid reasons: 65% refer to payer, 30% instruction cancelled, 5% account closed. The planted-problem rates are also
  illustrative.

The bank has its own random stream, so it never changes who the simulated world makes apply, write in or die.

## Rerun it

```
cd engine
python -m pytest tests/test_collections.py
python -c "from insurer.sim.light import run_light; c,_=run_light(months=12, seed=7); print(c.money.months[-1])"
```

Every nightly report on the `ops-data` branch has the full Collections desk under `collections`, including the
month's bank statement, the close pack and the bank's hidden list of planted problems, and its own rerun command.
The validation report is [docs/validation/collections.md](validation/collections.md).

## What comes next

What happens after a payment fails is the Credit control team's job (section 14): see
[credit-control.md](credit-control.md). Money waiting in suspense still doesn't stop a lapse on its own; the
re-presentation and the letters give the customer time to sort it out.

How the team is run (work queue, measures, one-command check, lessons): [back-office-pattern.md](back-office-pattern.md).
