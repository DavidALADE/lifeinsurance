# Validation report: underwriting

**Model:** Underwriting manual and Underwriting agent  
**Version:** ILLUSTRATIVE-MANUAL-0.1  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (testing, including outcome analysis by group); Principle 5 (human sign-off as a mitigant). TAS 100: Models (testing against expected results); Communication (limits stated).


## What it does
Decides whether to offer cover and on what terms: accept, a higher price, refer to the GP, postpone or decline.

## Agreement with expected decisions
* **50 of 50** scripted applications get the decision written out by hand from the published manual
  ([cases](https://github.com/DavidALADE/lifeinsurance/blob/main/tests/fixtures/scripted_applications.json)).
* The website's manual gives the engine's decision on **50 of 50**.
* **Repeat runs:** the same answer every time (the manual is rules, so this is expected; AI readings of free text are recorded and replayed, see the live AI report).
* **Expert-scored cases:** none yet. Without experienced underwriters, the comparison is with the published manual only.


## Outcomes by group (base run)
Adverse means declined or postponed. Deprivation quintile 1 is the most deprived fifth of areas. A gap is a prompt to investigate, not proof of unfairness: health differs between
groups, and the manual prices health. Region is in the [full results](results.json).

| Group | Value | Applicants | Adverse | Average rating |
| --- | --- | --- | --- | --- |
| sex | F | 2956 | 2.1% | 1.263 |
| sex | M | 3044 | 2.2% | 1.263 |
| imd quintile | 1 | 913 | 2.0% | 1.285 |
| imd quintile | 2 | 1075 | 2.1% | 1.251 |
| imd quintile | 3 | 1174 | 2.6% | 1.242 |
| imd quintile | 4 | 1279 | 2.3% | 1.266 |
| imd quintile | 5 | 1559 | 1.9% | 1.271 |
| age band | 10s | 89 | 2.2% | 1.247 |
| age band | 20s | 753 | 0.8% | 1.191 |
| age band | 30s | 1341 | 1.3% | 1.213 |
| age band | 40s | 1649 | 2.5% | 1.262 |
| age band | 50s | 1562 | 2.2% | 1.302 |
| age band | 60s | 606 | 4.6% | 1.366 |

Alerts the risk rules raise on this table: 0.


## Limits
* A short illustrative manual, not a reinsurer's manual.
* Sex is shown because UK law allows it to be monitored; it is not a rating factor.
