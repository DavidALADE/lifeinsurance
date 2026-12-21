# Validation report: live AI

**Model:** Open-weights models on Cloudflare Workers AI  
**Version:** see the model cards  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 1 (model inventory: AI models identified, versions pinned); Principle 5 (fallback to rules, caps). TAS 100: Not actuarial work.


## Cost
£0. The free plan refuses calls beyond the daily allowance rather than billing them; the rules then decide.
On 2026-12-21 (UTC), when this report was generated: 112 of a 9000-unit daily cap used; decisions served: none yet that day. Cost per decision: £0.

## Tests
85 of 85 gateway tests pass. Those on prompt injection and real-looking data:

| Test | Result |
| --- | --- |
| section 13: a failed payment carries the bank's reason; a cancelled instruction stops later collections | pass |
| the applicant's text goes to the model as quoted data, never as instructions | pass |
| documents escape what visitors type | pass |
| only structured answers are accepted: free text cannot instruct the decision | pass |
| applications outside the product or with real-looking data are refused | pass |

Those on caps and limits:

| Test | Result |
| --- | --- |
| nobody can claim without matching the policy; guesses are limited | pass |
| cap: 3 live applications per visitor a day, then rules; a new day resets it | pass |
| cap: AI calls per application | pass |
| cap: daily neuron cap stops live AI before Cloudflare's free allowance, and is visible | pass |
| caps: live AI for six messages a policy a day, then the rules; twenty messages a day in all | pass |

## Agreement between AI and rules
Not yet measured: it needs a set of live calls, recorded and replayed. Every live decision already records whether
the AI, a recording or the rules decided, and why.
