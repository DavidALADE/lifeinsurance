# Validation report: credit control

**Model:** Credit control agent (rules, AI may add vulnerability flags), second-line lapse check  
**Version:** credit_control 1.0.0, risk_compliance 1.2.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing, including outcome analysis by group); Principle 4 (an independent second-line check and an Ombudsman test set); Principle 5 (Customer care lead and Credit control manager sign-offs). TAS 100: Not actuarial work.


## What it does
When a premium isn't paid the agent acts on the bank's reason code, sends three letters inside a 30-day grace period,
reads every reply for signs of difficulty, offers support (new date, new Direct Debit, spread the arrears, a payment
holiday, less cover, a shorter term) and lapses a policy only when the record is complete. A flagged customer's lapse
needs the Customer care lead; every lapse needs the second line to agree on its own reading of the ledger. How it works
and every assumption: [docs/credit-control.md](../credit-control.md).

## Scripted cases
One scripted case per path (each reason code, never replies, job loss and a holiday, the manager's exception, a
write-off request, the AI adding and trying to remove a flag, a flagged lapse, a lapse held for a missing letter, the
second line, gate A, every restart rule): 22 passed.

## What happened to every arrears case, five years
| Run | Cases | Paid what was owed | Paid when collected again | Support arranged | Lapsed | Cancelled at the customer's request | Policy ended another way | Still open at the end |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 807 | 83 | 153 | 367 | 80 | 117 | 0 | 7 |
| Seed 7 | 796 | 93 | 136 | 369 | 71 | 118 | 1 | 8 |
| Seed 42 | 757 | 89 | 130 | 331 | 81 | 111 | 0 | 15 |

| Run | Letters | Signs of difficulty flagged | Lapses | Restarted after lapsing | Restart refused | Flagged lapses signed by the care lead | Manager exceptions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 1989 | 118 | 80 | 16 | 0 | 1 | 7 |
| Seed 7 | 1983 | 112 | 71 | 15 | 1 | 0 | 6 |
| Seed 42 | 1888 | 110 | 81 | 13 | 2 | 1 | 3 |

Support agreed, all three runs: move date 221, new mandate 398, payment holiday 259, reduce cover 59, spread arrears 130.

## No lapse without the record
| Run | Lapses | Second line agrees on re-reading the ledger | Lapses with fewer than three letters | Gate A | Month-end closes without a sign-off |
| --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 80 | 80 | 0 | passed | 60 of 60 |
| Seed 7 | 71 | 71 | 0 | passed | 60 of 60 |
| Seed 42 | 81 | 81 | 0 | passed | 60 of 60 |

## Outcome gaps by group (Consumer Duty)
Of the cases that ended saved or lapsed, base run. Cancellations at the customer's request and cases passed to claims
are left out. A gap is a prompt to look, not proof of unfairness: the simulated customers' behaviour does not depend on
age or area, so gaps here come from the reason code and from chance.

| Group | Value | Cases | Saved | Lapsed | Saved rate |
| --- | --- | --- | --- | --- | --- |
| flagged | no sign shown | 565 | 486 | 79 | 86% |
| flagged | showed difficulty | 118 | 117 | 1 | 99% |
| reason | 0 refer to payer | 514 | 466 | 48 | 91% |
| reason | 1 instruction cancelled | 112 | 94 | 18 | 84% |
| reason | B account closed | 38 | 29 | 9 | 76% |
| reason | no instruction | 19 | 14 | 5 | 74% |
| age_band | 10s | 3 | 2 | 1 | 67% |
| age_band | 20s | 69 | 62 | 7 | 90% |
| age_band | 30s | 139 | 121 | 18 | 87% |
| age_band | 40s | 203 | 184 | 19 | 91% |
| age_band | 50s | 177 | 156 | 21 | 88% |
| age_band | 60s | 92 | 78 | 14 | 85% |
| imd_quintile | Q1 | 156 | 137 | 19 | 88% |
| imd_quintile | Q2 | 153 | 133 | 20 | 87% |
| imd_quintile | Q3 | 164 | 141 | 23 | 86% |
| imd_quintile | Q4 | 92 | 84 | 8 | 91% |
| imd_quintile | Q5 | 118 | 108 | 10 | 92% |

## Ombudsman test set
5 of 5 published decisions on lapsed life policies: Larkfield's
rules treat the customer at least as well as the outcome the Ombudsman accepted. The decisions, linked, and the
comparison: [docs/credit-control.md](../credit-control.md#ombudsman-test-set-lapsed-life-policies).

## Limits
* How simulated customers reply, and how often they restart cover, are illustrative rates, published in
  `engine/insurer/sim/payers.py`. No open dataset measures them.
* The AI reading of replies is off in the nightly run (rules only); on the website Gemma may add flags and Qwen checks.
  Its catch rate on real wording is not measured.
* The Ombudsman decisions mostly predate ICOBS 2.7, so they show the floor, not today's standard.

## Running the team (section 15)
Every piece of the team's work is a ticket in one work queue with an owner and a due time. How it works and the
lessons: [docs/back-office-pattern.md](../back-office-pattern.md).

| Run | Tickets | For a person | Judged | On time | Due date moved (lapse held) | Open at the end |
| --- | --- | --- | --- | --- | --- | --- |
| Base (seed 1) | 1125 | 131 | 1114 | 1113 (100%) | 0 | 11 |
| Seed 7 | 1069 | 109 | 1059 | 1059 (100%) | 0 | 10 |
| Seed 42 | 1072 | 125 | 1046 | 1045 (100%) | 0 | 26 |

By kind, base run:

| Work | Tickets | Late |
| --- | --- | --- |
| Missed premium | 807 | 1 |
| Money not yet matched | 127 | 0 |
| Decide on unmatched money | 123 | 0 |
| Close the month | 60 | 0 |
| Support beyond the rules | 7 | 0 |
| Lapse of a customer showing difficulty | 1 | 0 |

A missed-premium ticket is late when the case is still open a round after its grace period ended: a lapse held for a
missing record, or waiting for the Customer care lead.

One-command check (`cd engine && python -m insurer team-check`):

| Check | Result | Detail |
| --- | --- | --- |
| scripted cases | pass | 22 passed |
| book errors | pass | 3 of 3 planted book errors stopped the close; other months closed on their own: yes |
| bank problems | pass | 20 of 20 problems planted by the bank handled as intended (0 held safely in suspense) |
| gate a | pass | every sign-off before the step it guards |
| work queue | pass | 37 tickets, 0 open at the end |
| reruns the same | pass | every team measure and every ticket identical on a second run |
