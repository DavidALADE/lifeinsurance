# How a back-office team is run: the pattern (build plan section 15)

Larkfield's first full back-office team is Collections and Credit control. It collects every premium, follows up money
that arrives any other way, reconciles the bank to the books, closes each month, and looks after customers who miss
a payment ([collections.md](collections.md), [credit-control.md](credit-control.md)). This page sets out the shape
that team shares with every team built after it, and what building it taught us.

Everything runs on synthetic customers, a simulated bank and fake money.

## The shape every team shares

1. **A work queue.** Every piece of work is a ticket with one shape: what it is, who owns it (an agent or a named
   human role), when it was opened, when it is due, when and how it was closed (`engine/insurer/queue.py`). The
   team's tickets:

   | Work | Owner | Due |
   | --- | --- | --- |
   | Missed premium | Credit control agent | End of the 30-day grace period |
   | Money not yet matched | Collections agent | 30 days, then a Finance manager decides |
   | Bank and books differ | Finance agent | The month-end close |
   | Close the month | Finance agent | 3 working days after month end |
   | Support beyond the rules | Credit control manager (person) | The next review round |
   | Lapse of a customer showing difficulty | Customer care lead (person) | The next review round |
   | Restart with a health change | Underwriter (person) | The next review round |
   | Sign a close that failed a check | Chief Finance Officer (person) | The next review round |
   | Decide on unmatched money | Finance manager (person) | The next review round |

   A ticket holds ids and amounts only, never names or bank details.
2. **Rules first, AI only for judgement.** Every decision the team makes is a published rule. AI is allowed in two
   narrow places: reading a customer's reply (it may add a sign of difficulty, never remove one) and choosing between
   policies that owe exactly the same amount (or the money waits in suspense). The nightly run uses the rules alone.
3. **An independent checker that reads the record, not the agent's answer.** Before any lapse, the second line
   rebuilds the case from the ledger (letters, offers, flags, sign-offs) and must agree. Gate A refuses any lapse
   without both. The month-end close is a fixed checklist the Finance agent can't skip.
4. **People only at deliberate points**, each named above, each simulated and labelled by default (or played by the
   visitor). No person is needed for the team to run.
5. **Planted problems with a hidden list.** The simulated bank plants the problems a real team meets and keeps a list
   the company never reads. Validation compares the two.
6. **Published measures**, each with a definition and a rerun command, in the monthly dataset on the
   [Company data](https://lifeinsurance.davidalade.com/analytics.html) page under "Running the team":

   | Area | Measure |
   | --- | --- |
   | Collection | Collected first time; collected on the second try |
   | Arrears | Amount owed by age: up to 30, 31 to 60, over 60 days |
   | Retention | Cases ending with cover kept; yearly lapse rate |
   | Reconciliation | Bank lines cleared automatically; differences; days to clear |
   | Month-end close | Working day the books closed; checks failed |
   | Consumer Duty | Kept cover: customers showing difficulty against everyone else (by age and deprivation in the validation report) |
   | Cost | Team decisions, AI allowance used, cost per decision |
   | Human load | Share of the team's work sent to a person, and why (the work queue says which kind) |
   | Checking | Share of planted problems handled as intended |
   | Speed | Work opened, closed and open; oldest open item; work done on time |

7. **Public tests.** One command checks the whole team:

   ```
   cd engine && python -m insurer team-check
   ```

   It runs the scripted arrears cases, a year with errors planted in the company's own books (each must stop the
   close) on top of the bank's planted problems, and the same year again (every measure and ticket must come out
   identical). On [How it's run](https://lifeinsurance.davidalade.com/how-its-run.html#collections) anyone can
   rerun last month's real bank reconciliation in the browser with problems of their own planted
   (`site/js/reconcile.js`, checked against the engine by `tests/test_reconcile_matches_engine.py`).
8. **A month-end.** The team's month ends with a close that either passes every check or stops for a signature.

## What building it taught us

1. **Check the current rules before copying common practice.** The plan's first lapse rule (two missed premiums and
   cover ends) is what many policies say and what the Ombudsman accepted in older complaints. Since July 2023 the
   FCA's ICOBS 2.7 says a firm must not cancel for missed premiums alone. We found it at design time, not after launch.
2. **The month-end close is the team's best test.** Two bugs in credit control (restart money landing in the next
   month's journal, and a policy restarted mid-month counted as having paid that month's premium) showed up first as months that wouldn't close. The
   checklist caught them before any test we had written for them.
3. **Any change to behaviour moves every headline figure.** Fewer lapses meant a different random path through the
   whole company: the five-year A/E went from 0.58 to 0.92 and one stress run dipped below 100% solvency. Figures
   must be quoted as seed ranges, and a small young book is fragile to a handful of deaths.
4. **A checker should rebuild the facts itself.** The second line reading the ledger, rather than trusting the
   agent's summary, is what makes "no lapse without letters" a guarantee instead of a promise.
5. **Make the queue visible early.** The simulation moves in monthly rounds, so the simulated people sign once a
   month. The queue shows that plainly; a live team would run rounds daily. Without a queue, waiting time is invisible.
6. **Every port to the website needs a parity test.** The same rules run in Python (nightly), in the browser and in
   the gateway. Each copy is checked against the engine on every change (letters, rules, reconciliation).
7. **Label what is assumed.** No open dataset says how UK life customers answer arrears letters. Those rates are
   illustrative, published and easy to change, and every report says so.
8. **AI costs nothing where rules suffice.** The team made thousands of decisions over five simulated years with no
   AI at all at night. AI is kept for reading free text, where rules miss things.

## Building the next team

David chooses the next team; finance is next (David, 20 December 2026). A new team starts from this page: list its
work as tickets with owners and due times, write its rules, decide where a person must sign, plant its problems with
a hidden list, define its measures, write the one-command check, and end its month with a checklist.
