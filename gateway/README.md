# Live AI gateway

A Cloudflare Worker between the Larkfield Life website and Workers AI (build plan section 2).

* **Models.** The working agents use Google Gemma 4 (`@cf/google/gemma-4-26b-a4b-it`). The checkers use Alibaba Qwen 3.8 (`@cf/qwen/qwen3.8-27b`; Qwen 3 30B was retired from Workers AI by December 2026), a different model family, so a checker doesn't share the agent's blind spots. Both are open-weights models, and their versions are recorded with every decision.
* **Cost.** Usage runs on Cloudflare's free allowance of 10,000 neurons a day. On the free plan, calls beyond the allowance are refused rather than billed, so the cost ceiling is £0. The gateway stops itself at 9,000.
* **Caps.** These are proven by `test/gateway.test.js`:
  * 3 live applications per visitor a day;
  * 12 AI calls per application;
  * the daily neuron cap;
  * a kill switch.
* **Fallbacks.** An identical case is answered from the recording. Anything else falls back to the published rules: a cap being hit, the AI being off, an AI error, a malformed answer, or the checker disagreeing.
* **Records.** Each decision records its source (`ai`, `recording` or `rules`), the reason, the models used and the estimated usage. The visitor's own words are never stored; the record holds a hash of them instead.
* **Policies.** Visitors' fictional policies are kept behind a passcode the visitor chooses (PBKDF2). Sign-in is locked after 10 failures a day. Records are deleted after 90 days.
* **Personal data.** Anything that looks like real personal data is refused: NHS, card, National Insurance or bank numbers.
* **No keys.** There is no key in this code or in the browser. The Worker reaches Workers AI through its binding.

| Route | What it does |
| --- | --- |
| `GET /api/health` | Shows whether live AI is on. |
| `GET /api/usage` | Shows today's usage against the cap, and how decisions were served. |
| `POST /api/applications` | Starts a live application. |
| `POST /api/tasks/:task` | Runs one task, e.g. `read_health_answer`. |
| `GET /api/decisions/:id` | Returns a decision record, for replay. |
| `POST /api/policies`, `POST /api/policies/open` | Stores a visitor's policy, then opens it again. |
| `POST /api/underwrite` | Section 3: applies the published underwriting manual to an application. Declines, postponements and referrals wait for an underwriter's sign-off before the customer is told, and so does cover over £500,000 (the Chief Underwriting Officer signs that). |
| `GET /api/underwriting/:id` | The customer's view. It moves on as the simulated GP report arrives (20 seconds) and a labelled simulated reviewer signs (45 seconds). |
| `GET`/`POST /api/underwriting/:id/review` | Lets the visitor play the reviewer: agree with the manual, or overrule it. |
| `GET /api/underwriting/:id/record`, `.../replay` | Returns the full decision record (no names or contact details), and reruns the manual on it. |
| `POST /api/onboard` | Section 4: turns an offer into a policy. The price comes from the underwriting record, never the browser. Runs the simulated identity and sanctions check, accepts only the demo bank details, and issues the policy and its four documents behind the visitor's passcode. One policy per offer; offers last 30 days. |
| `POST /api/policies/open` | Sign in with policy number and passcode (10 failures a day per policy). Returns the policy, messages and complaints, and moves on anything waiting for a simulated reviewer. |
| `POST /api/account/change` | Section 5: change contact details, payment day or trust; reduce cover or shorten the term (the new premium must be confirmed first). Rules in `site/js/servicing.js`. |
| `POST /api/account/message` | Section 5: message customer service. AI triage (staff model, then checker) with the engine's rules as fallback and floor; unsafe replies are replaced; 20 messages a policy a day, 6 with live AI. Complaints get an eight-week deadline. |
| `POST /api/account/review` | The visitor plays the Customer care lead or the Complaints handler. |
| `GET /api/contacts/:id/record` | One contact's classification, flags, deadline and sign-off, with no message text. |
| `GET /api/onboarding/:id/record` | The onboarding record, by onboarding id or policy number: checks, dates, premium and each document's SHA-256 fingerprint. No names, contact or bank details. |

## Shared with the website

`site/js/underwriting.js` (the manual), `site/js/rating.js` (prices), `site/js/onboarding.js` (onboarding rules), `site/js/documents.js` (policy documents), `site/js/servicing.js` (policy changes), `site/js/customer-service.js` (contact triage rules), `site/js/health-reading.js` (the rules reading) and `site/js/guard.js` (real-data refusal) are each one file, used by both the website and the gateway. The repository's Python tests check the manual, the prices, the policy dates and the customer service rules against the engine.

## Run the tests

```
cd gateway && npm test      # Node 22+, nothing to install
```

## Deploy

**Live since 18 December 2026** at `https://larkfield-gateway.larkfield-life.workers.dev`, with the D1 database `larkfield-gateway` in Western Europe. It was set up through the Cloudflare API, so it needs no GitHub secrets. `site/data/gateway.json` holds the address.

If the repository is ever given the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets, `.github/workflows/gateway.yml` redeploys on every push to `main`.

## Switching live AI off

Any one of these stops every live AI call at once. The website carries on with the published rules.

1. **Cloudflare dashboard:** go to Storage & Databases, then D1, then `larkfield-gateway`, then Console. Run `UPDATE settings SET value = 'off' WHERE key = 'live_ai';`. To switch it back on, run the same command with `'on'`.
2. **Ask Claude** in the project to switch live AI off. It uses the Cloudflare connection to run the same command.
3. **Actions tab:** run **Live AI on or off**. This only works once the secrets above exist.

`GET /api/health` shows the current state.
