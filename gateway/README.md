# Live AI gateway

A Cloudflare Worker between the Larkfield Life website and Workers AI (build plan section 2).

* **Models.** The working agents use Google Gemma 4 (`@cf/google/gemma-4-26b-a4b-it`). The checkers use Alibaba Qwen 3 (`@cf/qwen/qwen3-30b-a3b-fp8`), a different model family, so a checker doesn't share the agent's blind spots. Both are open-weights models, and their versions are recorded with every decision.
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

`.github/workflows/gateway.yml` deploys on every push to `main`, once the repository has the `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` secrets. It creates the D1 database the first time it runs. To stop all live AI at once, run **Live AI on or off** from the Actions tab.
