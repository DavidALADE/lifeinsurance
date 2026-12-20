# Validation report: reserving, solvency and investment

**Model:** Actuarial, Investment and Finance agents  
**Version:** actuarial 2.3.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (stress and sensitivity testing); Principle 4. TAS 100: Data; Assumptions; Models (reconciliation, stress testing).


## Reconciliation (end of the base run)
| Item | Amount |
| --- | --- |
| reserves net (£) | 16,332.03 |
| risk margin (£) | 439,373.79 |
| other liabilities (£) | 24,761.79 |
| scr (£) | 3,460,964.74 |
| assets (£) | 15,909,527.68 |
| own funds (£) | 15,429,060.07 |
| solvency ratio | 4.458 |

Assets less reserves, risk margin, other liabilities (claims agreed but unpaid, suspense: from the general ledger) and own funds: **£0.00** (within a penny, from rounding). Assets agree with
the books: **yes**.

Capital requirement by risk: mortality £887,411, catastrophe £1,010,981, interest rate £2,115,268, operational £490.

## Solvency under stress
| Run | Lowest solvency | End solvency | Gate B |
| --- | --- | --- | --- |
| Base: 5 years, gilt curves from Jan 2016 | 243% | 450% | passed |
| Deaths 25% above ONS | 93% | 187% | failed |
| Deaths 20% below ONS | 259% | 477% | passed |
| Gilt curves from Jan 2021 (includes the 2022 gilt shock) | 330% | 439% | passed |

## Asset-liability match
| Bucket | Assets | Liabilities (by sum assured) |
| --- | --- | --- |
| gilts short | 12% | 12% |
| gilts medium | 39% | 39% |
| gilts long | 49% | 49% |

Average maturity: assets 14.1 years, liabilities 14.04 years (bucket midpoints).

## Limits
* A simplified capital model, not the Solvency UK standard formula.
* Liabilities are matched by sum assured, a rough proxy for when claims fall due.
