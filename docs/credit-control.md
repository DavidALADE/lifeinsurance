# Credit control (build plan section 14)

When a premium isn't paid, Larkfield's Credit control team works out why, offers help, and ends cover only when the
record shows the customer was told and offered support. It runs every simulated month in the nightly back office,
straight after the collections run ([collections.md](collections.md)), and on the website in My account.

Everything is simulated: the customers, their replies and the bank. No real person or payment is involved.

## Why it changed

Until this section a policy lapsed after two missed premiums in a row, with nothing in between. Since 31 July 2023 the
FCA's insurance conduct rules say a firm must not cancel a policy solely because premiums were missed without first
considering the customer's circumstances and the support it could offer
([ICOBS 2.7](https://www.handbook.fca.org.uk/handbook/ICOBS/2/7.html)). The FCA's guidance on vulnerable customers
([FG21/1](https://www.fca.org.uk/publications/finalised-guidance/guidance-firms-fair-treatment-vulnerable-customers))
asks firms to notice signs of vulnerability and act on them. The rules below are Larkfield's reading of both.

## The rules (Credit control agent 1.0.0, `engine/insurer/agents/credit_control.py`)

1. **Act on the reason the bank gives.** The Bacs return code decides the first step:

   | Code | Meaning | First step |
   | --- | --- | --- |
   | 0 | Refer to payer (usually not enough money) | Letter on day 1; the premium is collected once more on day 10, with notice |
   | 1 | Instruction cancelled | Letter on day 1 asking whether they meant to cancel or want a new Direct Debit |
   | B | Account closed | Letter on day 1 asking for new bank details |
   | 2 | Payer deceased | No arrears letters. Passed to claims with one bereavement letter |

2. **Three contacts inside a 30-day grace period.** Day 1 (what happened), day 7 (the support on offer), day 21 (the
   last date before cover ends, and the same support). Cover continues during the grace period.
3. **Read every reply for difficulty and vulnerability.** Fixed rules look for the four FG21/1 drivers (health, life
   events such as bereavement, resilience such as job loss or debt, capability). An AI model may add a flag the rules
   missed but can never remove one. A request to write off the arrears always gets the same fixed reply: unpaid life
   premiums are not a debt, and the options below are what can help.
4. **Support the customer can choose.** Move the payment date, set up a new Direct Debit, spread the arrears over the
   next premiums, a payment holiday of up to 3 months (repaid over 12 months), reduce the cover or shorten the term.
   The agent never refuses support: a holiday longer than 3 months, or a second one within 12 months, goes to the
   Credit control manager.
5. **A lapse needs the record.** At the end of the grace period the agent checks that all three letters went out,
   support was offered, no arrangement is in place, no request is waiting and the case isn't with claims. If anything
   is missing the policy is held, not lapsed. If the customer was flagged as possibly vulnerable, the Customer care
   lead must sign the lapse. The Risk and compliance agent (second line, a different model family) re-checks the
   ledger record independently, and the lapse goes ahead only if it agrees. Gate A refuses any lapse without both.
6. **Restarting cover.** Within 3 months of the lapse: pay what's owed and cover restarts, no questions. From 3 to 6
   months: a short health declaration; no change restarts cover, any change goes to the Underwriter. After 6 months:
   apply again.

The website (`site/js/closure.js` 2.0.0) uses the same rules and the same letters; a test checks they are identical to
the engine's (`tests/test_closure_matches_engine.py`).

## How the simulated customers behave

The rates below are illustrative, not measured. No open dataset gives how UK life policyholders respond to arrears
letters. They are set so every path is exercised, and they are published so anyone can change them
(`engine/insurer/sim/payers.py`).

| Behaviour | Rate |
| --- | --- |
| Replies to a letter or gets in touch | 55% |
| Of those whose payment bounced (code 0): says why (difficulty) | 60% |
| Instruction cancelled (code 1): meant to cancel / sets up a new Direct Debit / silent | 50% / 30% / 20% |
| Account closed (code B): gives new details | 60% |
| Asks for the arrears to be written off | 5% |
| Asks for a holiday longer than 3 months | 5% |
| A collection retried on day 10 is paid | 35% |
| A lapsed customer restarts cover, each month for 6 months | 4% |
| Of 3-6 month restarts: health unchanged | 90% |

For scale: in the FCA's January 2024 cost-of-living survey, 11% of UK adults had missed a bill or credit payment in
the previous six months
([Financial Lives](https://www.fca.org.uk/publication/financial-lives/financial-lives-cost-of-living-jan-2024-recontact-survey-findings.pdf)).

## What it changes in the company's figures

Fewer policies lapse and more are cancelled: most customers who cancel their Direct Debit meant to end the policy,
and the team now records that as a cancellation at their request rather than a lapse. Some lapsed customers restart
their cover. Collections, the cash book and the month-end close all still balance every month. The five-year check,
with saved and lapsed cases broken down by age, area deprivation and whether the customer was flagged, is in
[docs/validation/credit-control.md](validation/credit-control.md).

## Ombudsman test set: lapsed life policies

Five published Financial Ombudsman Service decisions on life policies that lapsed for unpaid premiums. They are
linked, not copied; the summaries are our own words. In all five the Ombudsman did not uphold the complaint, so the
test is whether Larkfield's rules would have treated the customer at least as well as the outcome the Ombudsman
accepted. Most predate ICOBS 2.7.

| Decision | What happened | Ombudsman | What Larkfield's rules would do | At least as good? |
| --- | --- | --- | --- | --- |
| [DRN-3404139](https://www.financial-ombudsman.org.uk/decision/DRN-3404139.pdf) | Whole of life policy lapsed after two missed premiums; restarted once with a repayment plan; lapsed again after the customer cancelled the Direct Debit in a dispute; restart refused nine months later on health (BMI) | Not upheld: entitled to suspend cover and to refuse restart on health | Code 1 letter asks whether they meant to cancel; support offered on day 7; lapse only after day 30 with the record. At 9 months a restart means applying again, as here; from 3 to 6 months a declaration, with any change going to the Underwriter | Yes |
| [DRN-3963456](https://www.financial-ombudsman.org.uk/decision/DRN-3963456.pdf) | Decreasing term life; bank account closed, Direct Debit cancelled, lapsed after the second missed premium; long dispute over restart terms; the Ombudsman asked whether a payment holiday had been considered | Not upheld: a holiday wouldn't have helped without a new account | Code B letter on day 1 asks for new bank details; a holiday is offered on day 7 regardless; restart within 3 months needs only the arrears | Yes, and support is offered before the lapse rather than considered after a complaint |
| [DRN-3391336](https://www.financial-ombudsman.org.uk/decision/DRN-3391336.pdf) | Term policy; a seriously unwell policyholder cancelled the Direct Debit; the insurer couldn't show it sent the arrears letter, only the lapse letter | Not upheld: missing first letter was an error but made no difference | No lapse unless all three letters are on the record; any health or capability cue in a reply sends the lapse to the Customer care lead | Yes, stricter: this lapse would have been held |
| [DRN4139386](https://www.financial-ombudsman.org.uk/decision/DRN4139386.pdf) | Life policy lapsed; the customer missed the restart deadline, then a second extended deadline, and asked again months later | Not upheld: deadlines were clear | Restart within 3 months with no questions, 3 to 6 months with a declaration; deadlines stated in the lapse letter | Yes |
| [DRN-4222241](https://www.financial-ombudsman.org.uk/decision/DRN-4222241.pdf) | Joint term policy; Direct Debit failed for insufficient funds; cover ended after the 30-day grace period; the life insured died soon after | Not upheld: lapsed in line with the terms; lapse letter sent | Same 30-day grace period, but the premium is retried on day 10, three letters go out and support is offered before cover ends | Yes |

Result: 5 of 5 at least as good as what the Ombudsman accepted. The test set doesn't show the rules are right, only
that they don't fall below the standard these decisions set; Larkfield's rules go further because ICOBS 2.7 now asks
for more.

Not used: DRN-5243740 (a mortgage complaint, found by the same search).

## Rerun it

```
cd engine && python -m pytest tests/test_credit_control.py   # 22 scripted cases, one per path
python scripts/validate.py                                    # five-year check, writes docs/validation/credit-control.md
```
