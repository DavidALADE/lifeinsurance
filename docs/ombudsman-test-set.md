# Ombudsman test set for claims (build plan section 6)

Larkfield Life's claims decisions follow published rules (`site/js/claims.js`, a port of the engine's Claims agent,
version 1.0.0), shaped on the Consumer Insurance (Disclosure and Representations) Act 2012. To show where those rules
agree with how UK disputes are actually settled, we compare them with eight published Financial Ombudsman Service
decisions on non-disclosure in protection insurance. The decisions are linked, not copied; the summaries in
`tests/fixtures/ombudsman_claims.json` are our own words. `gateway/test/ombudsman.test.js` reruns the comparison on
every change.

## How each case is encoded

Larkfield's rules need two facts: was the undeclared matter discussed with the GP before the application, and would
the insurer have declined cover or charged more had it known. Each decision is reduced to those two facts and run
through the rules on a standard example policy.

## Result

| Decision | Product and claim | Ombudsman's finding | Outcome the Ombudsman accepted | Larkfield's rules | Agree? |
| --- | --- | --- | --- | --- | --- |
| [DRN-4559985](https://www.financial-ombudsman.org.uk/decision/DRN-4559985.pdf) | Term life, terminal illness claim | Careless; higher premium | Pay in proportion | Pay in proportion | Yes |
| [DRN-4652778](https://www.financial-ombudsman.org.uk/decision/DRN-4652778.pdf) | Life and critical illness, critical illness claim | Careless; no cover | Cancel, refund premiums | Cancel, keep premiums | No |
| [DRN-4837166](https://www.financial-ombudsman.org.uk/decision/DRN-4837166.pdf) | Life, death claim | Deliberate or reckless; no cover | Cancel; premiums could be kept (the insurer refunded them anyway) | Cancel, keep premiums | Yes |
| [DRN-5154864](https://www.financial-ombudsman.org.uk/decision/DRN-5154864.pdf) | Life with terminal illness cover | Careless; no cover | Cancel, refund premiums | Cancel, keep premiums | No |
| [DRN-5341163](https://www.financial-ombudsman.org.uk/decision/DRN-5341163.pdf) | Protection plan, critical illness claim | Careless; no cover | Cancel, refund premiums | Cancel, keep premiums | No |
| [DRN-5417880](https://www.financial-ombudsman.org.uk/decision/DRN-5417880.pdf) | Joint life, death claim | Careless or reckless, fair either way; no cover | Cancel, refund premiums | Cancel, refund premiums | Yes |
| [DRN-5456097](https://www.financial-ombudsman.org.uk/decision/DRN-5456097.pdf) | Two life policies, death claims | Careless; cover postponed | Cancel, refund premiums | Cancel, keep premiums | No |
| [DRN-4095564](https://www.financial-ombudsman.org.uk/decision/DRN-4095564.pdf) | Income protection | Deliberate or reckless; no cover | Cancel, keep premiums | Cancel, keep premiums | Yes |

**Whether the claim is paid: 8 of 8 agree. The full outcome: 4 of 8 agree.**

## What the differences show

All four differences are the same one. Larkfield's rules treat any undeclared matter that had been discussed with the
GP as deliberate or reckless, so the premiums are kept. In these four decisions the person had seen or spoken to a
doctor, yet the insurer and the Ombudsman treated the mistake as careless, often because the person had a plausible
reason to think it didn't matter (symptoms put down to anxiety, no diagnosis yet), and the premiums were refunded.
Larkfield's rule is harsher than practice on premiums, never on whether a claim is paid.

## Limits

- Eight decisions, found by searching the Ombudsman's published decisions on 18 December 2026. All eight went the
  insurer's way on whether to pay; the set needs decisions where the Ombudsman upheld the family's complaint.
- Three are critical illness, terminal illness or income protection claims rather than death claims. Larkfield sells
  life cover only; the non-disclosure rules are the same.
- Reducing a decision to two facts loses detail the Ombudsman weighs (how clear the question was, what the person
  could reasonably have known). That judgement is why a person signs every claim decision that isn't a full payment.
