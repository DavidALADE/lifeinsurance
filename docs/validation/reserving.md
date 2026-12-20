# Validation report: reserving, solvency and investment

**Model:** Actuarial, Investment and Finance agents  
**Version:** actuarial 2.4.0  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (stress and sensitivity testing); Principle 4. TAS 100: Data; Assumptions; Models (reconciliation, stress testing).


## Reconciliation (end of the base run)
| Item | Amount |
| --- | --- |
| reserves net (£) | 8,368.31 |
| risk margin (£) | 277,850.57 |
| other liabilities (£) | 24,761.79 |
| scr (£) | 2,427,072.11 |
| assets (£) | 11,827,628.82 |
| own funds (£) | 11,516,648.15 |
| solvency ratio | 4.745 |

Assets less reserves, risk margin, other liabilities (claims agreed but unpaid, suspense: from the general ledger) and own funds: **£0.00** (within a penny, from rounding). Assets agree with
the books: **yes**.

Capital requirement by risk: mortality £556,319, catastrophe £643,635, interest rate £1,576,082, operational £251.

## Solvency under stress
| Run | Lowest solvency | End solvency | Gate B |
| --- | --- | --- | --- |
| Base: 5 years, gilt curves from Jan 2016 | 328% | 553% | passed |
| Deaths 25% above ONS | 174% | 577% | passed |
| Deaths 20% below ONS | 335% | 548% | passed |
| Gilt curves from Jan 2021 (includes the 2022 gilt shock) | 345% | 428% | passed |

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
