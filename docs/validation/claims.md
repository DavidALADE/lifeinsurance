# Validation report: claims

**Model:** Claims rules and Claims agent  
**Version:** 1.1.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing); Principle 4 (independent benchmark: Ombudsman decisions); Principle 5 (sign-off). TAS 100: Models; Communication.


## What it does
Checks a death claim against the policy and the (simulated) GP record, and decides what to pay under the Consumer
Insurance (Disclosure and Representations) Act 2012.

## Scripted claims: 9 of 9 as expected
| Case | Description | Expected | Decision | Sign-off | As expected |
| --- | --- | --- | --- | --- | --- |
| clean | Declaration matches the GP record | pay_full | pay_full | none | yes |
| clean-large | Clean claim over £250,000 needs the Claims manager | pay_full | pay_full | claim_decision | yes |
| careless-rated | Careless: undisclosed controlled hypertension would have meant a higher price | pay_proportionate | pay_proportionate | claim_decision | yes |
| careless-same | Careless: undisclosed condition that wouldn't have changed the price | pay_full | pay_full | none | yes |
| careless-decline | Careless: undisclosed recent heart attack would have meant no cover | avoid_refund_premiums | avoid_refund_premiums | claim_decision | yes |
| deliberate | Condition the GP had discussed with them: treated as careless and flagged for the Claims manager (CIDRA s.5(4)) | avoid_refund_premiums | avoid_refund_premiums | claim_decision | yes |
| outside-term | Death after the end of the term | decline_not_covered | decline_not_covered | claim_decision | yes |
| not-in-force | Policy had lapsed | decline_not_covered | decline_not_covered | claim_decision | yes |
| declared-ok | Condition on the GP record was declared | pay_full | pay_full | none | yes |

## Financial Ombudsman decisions
Eight published decisions on non-disclosure ([test set](https://github.com/DavidALADE/lifeinsurance/blob/main/docs/ombudsman-test-set.md)), encoded as our rules see them.

* Whether to pay: **8 of 8** agree.
* Full outcome from the rules alone: **6 of 8**.
* With the Claims manager's finding that an omission was deliberate: **8 of 8**. The rules never
  presume deliberate (CIDRA s.5(4) puts that on the insurer); they flag the case for the manager.

| Decision | Ombudsman | Our rules | Manager can reach it |
| --- | --- | --- | --- |
| [DRN-4559985](https://www.financial-ombudsman.org.uk/decision/DRN-4559985.pdf) | pay_proportionate | pay_proportionate | yes |
| [DRN-4652778](https://www.financial-ombudsman.org.uk/decision/DRN-4652778.pdf) | avoid_refund_premiums | avoid_refund_premiums | yes |
| [DRN-4837166](https://www.financial-ombudsman.org.uk/decision/DRN-4837166.pdf) | avoid_keep_premiums | avoid_refund_premiums | yes |
| [DRN-5154864](https://www.financial-ombudsman.org.uk/decision/DRN-5154864.pdf) | avoid_refund_premiums | avoid_refund_premiums | yes |
| [DRN-5341163](https://www.financial-ombudsman.org.uk/decision/DRN-5341163.pdf) | avoid_refund_premiums | avoid_refund_premiums | yes |
| [DRN-5417880](https://www.financial-ombudsman.org.uk/decision/DRN-5417880.pdf) | avoid_refund_premiums | avoid_refund_premiums | yes |
| [DRN-5456097](https://www.financial-ombudsman.org.uk/decision/DRN-5456097.pdf) | avoid_refund_premiums | avoid_refund_premiums | yes |
| [DRN-4095564](https://www.financial-ombudsman.org.uk/decision/DRN-4095564.pdf) | avoid_keep_premiums | avoid_refund_premiums | yes |

## Limits
* All eight decisions went the insurer's way; none upheld for a consumer were found.
* GP records are simulated.
