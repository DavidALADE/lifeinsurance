# Validation report: pricing basis

**Model:** Pricing basis and Pricing agent  
**Version:** ONS-2023-25-BUY  
**Regenerate:** `python scripts/validate.py` (fixed seeds; figures reproduce exactly)  
**Benchmarks (our reading):** SS1/23 Principle 3 (development, implementation and use: testing against outcomes, sensitivity); Principle 4 (validation). TAS 100: Data (sources, checks); Assumptions (mortality, selection); Models (testing).


## What it does
Turns cover, term, age, smoking and the underwriting rating into a monthly premium, from published death rates (ONS
national life tables, England, 2023 to 2025) adjusted for the kind of people who buy cover (FCA Financial Lives 2024).

## Results
**Example price.** A 30-year-old non-smoker, £250,000 over 25 years: **£30.77** a month. Published UK
examples run from £6.50 to £15.00. The gap and each adjustment are explained in the
[pricing study](https://github.com/DavidALADE/lifeinsurance/blob/main/engine/docs/pricing-study.md).

**Actual against expected deaths, and solvency.** Simulated deaths are compared with the deaths the *starting* basis
expected, over the whole run. The simulated world draws deaths from ONS rates and NHANES health effects, so this tests
whether the basis is consistent with the world it prices, not with real claims experience (there is none).

| Run | Policies written | Deaths | Expected | A/E | Lowest solvency | Basis changes | Gate A | Gate B |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Base: 5 years, gilt curves from Jan 2016 | 4152 | 27 | 32.05 | 0.842 | 263% | 4 | pass | passed |
| Same, seed 7 | 4055 | 24 | 32.72 | 0.734 | 417% | 3 | pass | passed |
| Same, seed 42 | 4150 | 36 | 31.76 | 1.133 | 115% | 4 | pass | passed |
| Deaths 25% above ONS | 4152 | 32 | 31.88 | 1.004 | 154% | 5 | pass | passed |
| Deaths 20% below ONS | 4188 | 23 | 32.25 | 0.713 | 269% | 5 | pass | passed |
| Gilt curves from Jan 2021 (includes the 2022 gilt shock) | 4152 | 27 | 32.05 | 0.842 | 237% | 4 | pass | passed |

The risk appetite is 150%; the regulator's minimum is 100%. Solvency fell below the appetite at some point in: Same, seed 42. The risk rules raise a high-severity alert in any month below it; solvency never fell below 100%.

## Limits
* No real claims experience: A/E is against a simulated world built from the same public tables.
* Prices sit above the market; the pricing study publishes why.
* Few deaths in five years of a young book, so A/E is uncertain: it is shown across three seeds for that reason.
