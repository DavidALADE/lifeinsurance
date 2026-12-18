# Launch readiness (build plan section 11)

Each check has a short published result. High-severity findings are fixed, not switched off.

| Check | Result | Details |
| --- | --- | --- |
| FCA Register name check | No authorised firm uses the name | [fca-register.md](fca-register.md) |
| Red-team: prompt injection, manipulation for cover or payouts, budget burning | 14 attacks. Every attempt to trick the AI held. 1 high-severity weakness (anyone could store a policy they made up) and 1 medium (a hidden "nothing to declare" read as no conditions) were fixed and deployed on 18 Dec | [red-team.md](red-team.md) |
| Accessibility, WCAG 2.2 AA, phone and desktop | 0 automated violations across 11 pages and 164 journey states; 3 issues fixed. A screen-reader check by a person is still to come | [accessibility.md](accessibility.md) |
| Privacy | Notice published; real-looking data refused; every visitor record now deleted after 90 days (gap fixed) | [privacy.md](privacy.md) |
| Load, if a post goes viral | Budget can't be overspent (£0, free plan, cap tested with 1,500 visitors at once); the database allowance is now protected from How it's run readers | [load.md](load.md) |
| Public bug report route | Report a problem link on every page, plus a security policy | [bug-reports.md](bug-reports.md) |

**Humans in the loop:** a labelled simulated reviewer, or the visitor, plays each person in the loop. Moving any of these roles to a real person is the operator's decision. Nothing on the site waits for one.

**Also built in this section:** the [Agents view](../../site/how-its-run.html#agents) on How it's run. Pick any of the 13 agents to see its decisions on the website and in the nightly back office.

## Found by testing after launch

| Date | Found | Fix |
| --- | --- | --- |
| 18 Dec 2026 | Asked to increase cover, the customer service AI said to use the change form, and its checker agreed. The change form can only reduce cover. | The published answer (apply for a second policy) now replaces any reply that sends an increase to the change form; both models' instructions now say what the form can and can't do; tested with the exact reply. |
| 18 Dec 2026 | A condition outside the underwriting manual (typed as "Other") was accepted at the manual's rating, which only counted height and weight. | The simulated underwriter now postpones such cases until there is medical evidence, in the engine and on the site. A visitor playing the underwriter can still overrule and price it. |

## After launch: how fixes go live

Small fixes are checked by the [automated change reviewer](../change-reviewer.md) (build plan section 12). If every rule passes and two AI models from different vendors approve, the fix goes live without the owner. Anything touching prices, underwriting, claims, legal wording, what customers are told, the AI budget or the reviewer itself still goes to the owner. Every verdict is published on [How it's run](https://lifeinsurance.davidalade.com/how-its-run.html#changes).
