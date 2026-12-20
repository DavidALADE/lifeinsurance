# Validation report: reserving, solvency and investment

**Model:** Actuarial, Investment and Finance agents  
**Version:** actuarial 2.1.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (stress and sensitivity testing); Principle 4. TAS 100: Data; Assumptions; Models (reconciliation, stress testing).


## Reconciliation (end of the base run)
| Item | Amount |
| --- | --- |
| reserves net (£) | 0.00 |
| risk margin (£) | 315,964.31 |
| scr (£) | 3,216,887.37 |
| assets (£) | 16,873,458.24 |
| own funds (£) | 16,557,493.93 |
| solvency ratio | 5.147 |

Assets less reserves less risk margin less own funds: **£-0.00** (within a penny, from rounding). Assets agree with
the books: **yes**.

Capital requirement by risk: mortality £0, catastrophe £980,400, interest rate £2,236,487, operational £0.

## Solvency under stress
| Run | Lowest solvency | End solvency | Gate B |
| --- | --- | --- | --- |
| Base: 5 years, gilt curves from Jan 2016 | 330% | 507% | passed |
| Deaths 25% above ONS | 188% | 207% | passed |
| Deaths 20% below ONS | 406% | 490% | passed |
| Gilt curves from Jan 2021 (includes the 2022 gilt shock) | 366% | 462% | passed |

## Asset-liability match
| Bucket | Assets | Liabilities (by sum assured) |
| --- | --- | --- |
| gilts short | 13% | 13% |
| gilts medium | 38% | 38% |
| gilts long | 49% | 48% |

Average maturity: assets 13.95 years, liabilities 13.9 years (bucket midpoints).

## Limits
* A simplified capital model, not the Solvency UK standard formula.
* Liabilities are matched by sum assured, a rough proxy for when claims fall due.
