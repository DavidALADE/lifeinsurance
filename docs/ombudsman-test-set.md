# Ombudsman test set for claims (build plan section 6)

Larkfield Life's claims decisions follow published rules (`site/js/claims.js`, a port of the engine's Claims agent,
version 1.1.0), shaped on the Consumer Insurance (Disclosure and Representations) Act 2012. To show where those rules
agree with how UK disputes are actually settled, we compare them with eight published Financial Ombudsman Service
decisions on non-disclosure in protection insurance. The decisions are linked, not copied; the summaries in
`tests/fixtures/ombudsman_claims.json` are our own words. `gateway/test/ombudsman.test.js` reruns the comparison on
every change.

## How each case is encoded

Larkfield's rules need two facts: was the undeclared matter discussed with the GP before the application, and would
the insurer have declined cover or charged more had it known. Each decision is reduced to those two facts and run
through the rules on a standard example policy.

## Result

Version 1.0.0 of the rules treated any undeclared matter the GP had discussed with the person as deliberate or
reckless, so the premiums were kept. Against these eight decisions it agreed on whether to pay in 8 of 8 but on the
full outcome in only 4 of 8: in four cases the person had seen or spoken to a doctor, yet the insurer and the
Ombudsman treated the mistake as careless and the premiums were refunded. David decided on 18 December 2026 to align
with that practice. In version 1.1.0 the rules never presume a deliberate or reckless misrepresentation, because the
law says it is for the insurer to show it ([CIDRA s.5(4)](https://www.legislation.gov.uk/ukpga/2012/6/section/5)).
Every undeclared condition is treated as careless; one the GP had discussed is flagged GP_DISCUSSED_BEFORE_APPLYING,
and only the Claims manager can then find it deliberate or reckless, with a note giving the reasons.

| Decision | Product and claim | Ombudsman's finding | Outcome the Ombudsman accepted | Larkfield's rules (1.1.0) | Agree? |
| --- | --- | --- | --- | --- | --- |
| [DRN-4559985](https://www.financial-ombudsman.org.uk/decision/DRN-4559985.pdf) | Term life, terminal illness claim | Careless; higher premium | Pay in proportion | Pay in proportion | Yes |
| [DRN-4652778](https://www.financial-ombudsman.org.uk/decision/DRN-4652778.pdf) | Life and critical illness, critical illness claim | Careless; no cover | Cancel, refund premiums | Cancel, refund premiums (flagged) | Yes |
| [DRN-4837166](https://www.financial-ombudsman.org.uk/decision/DRN-4837166.pdf) | Life, death claim | Deliberate or reckless; no cover | Cancel; premiums could be kept (the insurer refunded them anyway) | Cancel, refund premiums (flagged: the Claims manager can find deliberate) | On paying; premiums only with the Claims manager's finding |
| [DRN-5154864](https://www.financial-ombudsman.org.uk/decision/DRN-5154864.pdf) | Life with terminal illness cover | Careless; no cover | Cancel, refund premiums | Cancel, refund premiums (flagged) | Yes |
| [DRN-5341163](https://www.financial-ombudsman.org.uk/decision/DRN-5341163.pdf) | Protection plan, critical illness claim | Careless; no cover | Cancel, refund premiums | Cancel, refund premiums (flagged) | Yes |
| [DRN-5417880](https://www.financial-ombudsman.org.uk/decision/DRN-5417880.pdf) | Joint life, death claim | Careless or reckless, fair either way; no cover | Cancel, refund premiums | Cancel, refund premiums | Yes |
| [DRN-5456097](https://www.financial-ombudsman.org.uk/decision/DRN-5456097.pdf) | Two life policies, death claims | Careless; cover postponed | Cancel, refund premiums | Cancel, refund premiums (flagged) | Yes |
| [DRN-4095564](https://www.financial-ombudsman.org.uk/decision/DRN-4095564.pdf) | Income protection | Deliberate or reckless; no cover | Cancel, keep premiums | Cancel, refund premiums (flagged: the Claims manager can find deliberate) | On paying; premiums only with the Claims manager's finding |

**Whether the claim is paid: 8 of 8 agree. The full outcome from the rules alone: 6 of 8. With the Claims manager's
finding, which the rules make available in both remaining cases: 8 of 8.**

## What the remaining differences show

The two decisions the Ombudsman found deliberate or reckless turned on judgement about what the person knew: a
direct question answered "no" after specific advice, or ongoing treatment and abnormal results at the time of
applying. Our rules can't make that judgement from a medical record, and the law doesn't let an insurer presume it,
so they leave it to a person. Where a claims manager doesn't make the finding, the family gets the premiums back,
which is the more generous error.

## Limits

- Eight decisions, found by searching the Ombudsman's published decisions on 18 December 2026. All eight went the
  insurer's way on whether to pay; the set needs decisions where the Ombudsman upheld the family's complaint.
- Three are critical illness, terminal illness or income protection claims rather than death claims. Larkfield sells
  life cover only; the non-disclosure rules are the same.
- Reducing a decision to two facts loses detail the Ombudsman weighs (how clear the question was, what the person
  could reasonably have known). That judgement is why a person signs every claim decision that isn't a full payment.
