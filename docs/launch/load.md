# Launch check: load, if a post goes viral (build plan section 11)

**Result: the AI budget can't be overspent, and every visitor still gets an answer. One weakness, readers of How it's run using up the free database allowance, has been fixed. If a spike goes past Cloudflare's free daily limits, the live service returns errors until midnight UTC; the website itself stays up and falls back to the published rules.**

## Budget: the caps hold

- **Cost is £0 by construction.** The Cloudflare account is on the Workers Free plan. This was confirmed on 18 December by a call to a paid-only model, which was refused with code 5035. On that plan, Workers AI refuses calls beyond the free 10,000 units a day rather than billing them, and our own cap stops at 9,000.
- **Load test** (`gateway/test/load.test.js`): 1,500 visitors at once, each from a different address, made 6,000 health readings with hundreds of AI calls in flight together. Usage stayed under the cap (7,547 of 9,000 units in the test's pricing). Every request got a correct answer: 135 from the AI and 5,865 from the published rules once the AI allowance ran out. Each call's units are reserved before it starts, in a single database update, so parallel calls can't overshoot.
- **In real use**, an AI call costs about 11 units (measured in the red-team run), so the daily allowance covers roughly 400 AI-read answers. After that, everyone gets rule-based answers until midnight UTC. The How it's run page shows this live.

## Free platform limits

| Limit (free plan) | What uses it | What happens if a spike passes it |
| --- | --- | --- |
| [Workers: 100,000 requests a day](https://developers.cloudflare.com/workers/platform/limits/#daily-requests) | Every live-service call (a full application and policy set-up is about 10) | The live service returns errors until midnight UTC. The website keeps working: quotes are worked out in the browser, the application falls back to the published rules, and policy set-up falls back to a policy kept in the visitor's own browser. |
| [D1: 5 million rows read a day](https://developers.cloudflare.com/d1/platform/pricing/) | Mostly readers of How it's run | **Fixed:** the feed, usage, overnight checks and endings summary are now kept for 15 seconds by each Worker instance. A test shows that 1,000 readers cost one read of each summary. |
| [D1: 100,000 rows written a day](https://developers.cloudflare.com/d1/platform/pricing/) | Applications, policies, messages, claims | Roughly 10,000 full applications a day before writes are refused |
| [GitHub Pages: soft 100 GB a month](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) | The website's pages | Far above any expected traffic; the site is small static files |

## Switches

- The live AI can be switched off at any time; everything then runs on the published rules.
- Moving to Workers Paid (US$5 a month) would lift the request limit. It would also mean Workers AI could bill beyond the free allowance. Our 9,000-unit cap would still stop it, but the budget would then depend on our cap alone, not on the plan. That is the operator's decision; nothing here assumes it.
