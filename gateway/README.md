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
