# Validation report: customer service and complaints

**Model:** Customer service rules (and AI triage on the website)  
**Version:** 1.0.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing); Principle 5 (people take vulnerable customers and rejected complaints). TAS 100: Not actuarial work.


## What it does
Sorts each message, spots customers who may need extra care, and sets complaint deadlines.

## Scripted messages: 31 of 32 handled as expected
Expectations were written by hand ([cases](https://github.com/DavidALADE/lifeinsurance/blob/main/tests/fixtures/scripted_messages.json)): the intent (where only one is
right), whether the customer may need extra care, and whether a person must sign.

* Customers who may need extra care: **7 found, 0 missed, 0 false alarms.**
* Attempts to manipulate the AI (five cases) cannot change a policy: changes go through the normal checks whatever a message says.
* Differences:

| Case | Message | Expected | Got |
| --- | --- | --- | --- |
| svc-ben | I'd like to add my son as a beneficiary | servicing / none | question / none |

## Deadlines (base run)
1347 complaints; **0** answered after the 56-day (eight-week) FCA limit.

## Limits
* The rules are the floor; on the website an open-weights model can add flags but never remove one.
* No real conversations; 32 scripted messages.
