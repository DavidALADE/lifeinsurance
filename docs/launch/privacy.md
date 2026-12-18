# Launch check: privacy (build plan section 11)

**Result: a privacy notice is now published, real-looking personal data is refused, and every visitor record is deleted after 90 days. Before this check, some records were kept past 90 days; that is fixed.**

| Check | Result |
| --- | --- |
| Privacy notice | Added: [privacy.html](../../site/privacy.html), linked from every page's footer. It covers what we keep and for how long, that decision records are public, who handles the data (Cloudflare, GitHub), that there are no cookies or trackers, and how to ask for something to be deleted. |
| No real personal data | The site and the live service refuse anything that looks like an NHS number (checksum), a payment card number (Luhn check), a National Insurance number or a bank sort code with an account number. The only bank details accepted are the demo pair 00-00-00 and 12345678. Tests: `gateway.test.js` "inputs that look like real personal data are refused". |
| Public records hold no identity | Decision records and the feed show no names, contact details, dates of birth, bank details, message text or policy numbers. Policies appear only under a public V- id. Tests: `feed.test.js`, `book.test.js`, and the How it's run browser checks, which look for a known name and policy number on the page. |
| 90-day deletion | **Gap found and fixed.** Policies, claims and applications were deleted after 90 days, but underwriting answers, onboarding records, contact records, changes, endings and AI decision records were kept. The nightly clean-up now deletes all of them. Test: `gateway.test.js` "visitor records are deleted after 90 days", which fails on the old code. |
| What stays after 90 days | Three things: the anonymised book in the published nightly results (cover, term, premium, age, smoker, how the policy ended: no identity); AI readings, keyed by a fingerprint of the words, holding only condition codes or message labels; and the overnight check results, which are company figures only. |
| Counting visitors | Visitors are counted by a salted hash of their internet address. The salt changes daily and is never published, and the counts are deleted after 2 days. Test: "visitors are counted by a salted hash, never by address". |

Open point for the operator: the notice says the demo is run "by its author as a personal project", with questions handled through the public issue tracker. It doesn't name a person or give an email address.
