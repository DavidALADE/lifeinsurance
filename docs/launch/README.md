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
