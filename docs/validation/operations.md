# Validation report: onboarding and endings

**Model:** Onboarding checks; cancellation, lapse and expiry rules  
**Version:** see the model cards  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing). TAS 100: Not actuarial work.


## What it does
Sets up a policy (simulated identity and sanctions checks, a demo Direct Debit, documents), and ends it: cancellation
with a full refund within 30 days, lapse after a 30-day grace period with letters and support (see the credit
control report), expiry at the end of the term. These are rules
with no judgement, so validation is testing that each path does what the rules say.

## Onboarding tests
| Test | Result |
| --- | --- |
| an accepted offer becomes a policy whose documents match the decision record | pass |
| a rated-up offer keeps its higher price, and the schedule says why | pass |
| only the demo bank details are accepted; anything that could be real is refused | pass |
| the identity check: the simulated sanctions list stops the policy; a date of birth must match the quote | pass |
| an offer becomes at most one policy, only within 30 days, and only if there is an offer | pass |
| a trust needs a trustee and shares adding up to 100% | pass |
| documents escape what visitors type | pass |

## Ending tests
| Test | Result |
| --- | --- |
| cancelling within 30 days: confirm first, cancelled from the start, letter; no more changes | pass |
| the refund rule: every premium back within 30 days, none after | pass |
| section 14: a missed payment opens an arrears case with letters and 30 days' grace; cover lapses only after it | pass |
| a death after the lapse isn't covered | pass |
| the end of the term: the policy expires with a letter | pass |
| cancelling because it's unaffordable goes to the Customer care lead the same day | pass |
| section 13: a failed payment carries the bank's reason; a cancelled instruction stops later collections | pass |
| section 14: a payment holiday keeps cover going; what was missed is collected over 12 months | pass |
| section 14: a longer holiday waits for a Credit control manager; a flagged customer's lapse for the Customer care lead | pass |
| section 14: a lapsed policy restarts within 6 months by paying what's owed | pass |

## Website and engine agree
Python parity tests (onboarding and endings): 4 passed.

## Limits
* Identity, sanctions and bank checks are simulated: only demo details are accepted.
