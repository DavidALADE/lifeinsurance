# Validation report: reserving, solvency and investment

**Model:** Actuarial, Investment and Finance agents  
**Version:** actuarial 2.1.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (stress and sensitivity testing); Principle 4. TAS 100: Data; Assumptions; Models (reconciliation, stress testing).


## Reconciliation (end of the base run)
| Item | Amount |
| --- | --- |
| reserves net (£) | 5,047.27 |
| risk margin (£) | 385,887.87 |
| scr (£) | 3,395,587.77 |
| assets (£) | 16,683,173.53 |
| own funds (£) | 16,292,238.40 |
| solvency ratio | 4.798 |

Assets less reserves less risk margin less own funds: **£-0.01** (within a penny, from rounding). Assets agree with
the books: **yes**.

Capital requirement by risk: mortality £545,770, catastrophe £1,060,125, interest rate £2,203,073, operational £151.

## Solvency under stress
| Run | Lowest solvency | End solvency | Gate B |
| --- | --- | --- | --- |
| Base: 5 years, gilt curves from Jan 2016 | 263% | 422% | passed |
| Deaths 25% above ONS | 154% | 468% | passed |
| Deaths 20% below ONS | 269% | 404% | passed |
| Gilt curves from Jan 2021 (includes the 2022 gilt shock) | 237% | 446% | passed |

## Asset-liability match
| Bucket | Assets | Liabilities (by sum assured) |
| --- | --- | --- |
| gilts short | 12% | 13% |
| gilts medium | 39% | 40% |
| gilts long | 48% | 48% |

Average maturity: assets 13.93 years, liabilities 13.89 years (bucket midpoints).

## Limits
* A simplified capital model, not the Solvency UK standard formula.
* Liabilities are matched by sum assured, a rough proxy for when claims fall due.
