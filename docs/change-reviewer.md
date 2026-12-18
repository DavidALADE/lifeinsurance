# The automated change reviewer

Build plan section 12. Routine changes to Larkfield Life go live without the owner. Anything that changes what the
company decides, charges or promises still goes to him.

## How a change is reviewed

1. Every proposed change (pull request) states what was asked and who asked, and lists any new decision it makes, or
   "None" ([template](../.github/pull_request_template.md)).
2. The tests run. When they pass, the [reviewer workflow](../.github/workflows/change-review.yml) starts. GitHub runs
   it as it stands on `main`, so a change can't alter its own review.
3. **Rules first** ([gateway/src/change-rules.js](../gateway/src/change-rules.js)). No model can override them. A
   change goes to the owner unless all of these pass:

   | Rule | Why |
   | --- | --- |
   | From this repository, not an outside contributor | Only people with write access can propose a change that may merge itself |
   | Proposed to `main`, open, not a draft, not labelled `hold` or `needs-david` | The owner can stop any change |
   | Every check passed, merges cleanly | Tests are the first line of defence |
   | At most 12,000 characters of diff and 30 files | A model can only judge what it can read whole |
   | Touches no protected file | See below |
   | Keeps the demo banner | Required by FSMA s.24 |
   | Removes no tests | Tests are never deleted to get a change through |
   | States what was asked, and declares no new decision | The models judge the change against the ask |

4. **Two models from different vendors** ([gateway/src/change-review.js](../gateway/src/change-review.js)). Gemma 4
   reviews the change against the ask: does every part serve the ask, does it decide anything new, does it change
   what customers are told, are tests weakened? Qwen 3.8 checks that review. Both must approve. The description and
   diff are passed to the models as data, never as instructions.
5. If everything passes, the reviewer merges exactly the version it reviewed, republishes the site and comments on
   the change with its reasons. Otherwise it labels the change `needs-david` and comments why.
6. Every review is published at `GET /api/changes` and on the [How it's run page](https://lifeinsurance.davidalade.com/how-its-run.html#changes).

## Protected files: always the owner's decision

Prices (rating basis, pricing and actuarial agents, mortality data), underwriting rules, claims rules, legal wording
(privacy notice, policy documents, licence, security policy), what customers are told or promised (customer service,
servicing, closure and onboarding rules, AI instructions), the AI budget and limits, database changes, workflows and
the reviewer itself. The full list, with patterns, is `PROTECTED` in
[change-rules.js](../gateway/src/change-rules.js) and is also served by `GET /api/changes`.

## Security and cost

- **No stored secret.** The workflow proves who it is with GitHub's signed identity token (OpenID Connect). The
  gateway checks the signature against GitHub's published keys, and that the token names this repository and the
  reviewer workflow on `main` ([gateway/src/oidc.js](../gateway/src/oidc.js)). Nobody else can ask for a review.
- **The gateway checks again.** It re-applies every rule it can judge from the change itself, whatever the workflow
  sent.
- **Cost.** Reviews use the same free Workers AI allowance as the website, at most 10 a day. No model runs on a
  change the rules already send to the owner. If AI is off, over its cap or unavailable, the change goes to the
  owner.
- **Off switch.** Setting `change_reviewer` to `off` in the gateway's settings sends every change to the owner.

## Limits

- A change to the AI gateway is merged but its Worker still needs a separate redeploy. The reviewer labels such
  changes `needs-worker-deploy`.
- Two models agreeing is not proof. The rules decide what the models may judge at all, and every review is public so
  mistakes can be found.

## Replay of past changes

The rules were replayed on all 15 changes made before the reviewer existed (18 Dec 2026). All 15 would have gone to
the owner: each built a whole plan section or changed prices, underwriting, claims, customer wording or the
workflows, and 14 of the 15 were larger than a model can review whole. The reviewer is for the small, routine fixes
that follow launch, not for building new sections. The replay is `node scripts/replay_changes.mjs`.

## Tests

`gateway/test/change-review.test.js` (rules, identity check, planted bad changes, injection, caps) and
`gateway/test/change-review-workflow.test.js` (the workflow script end to end against a stand-in GitHub).
