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
| Base: 5 years, gilt curves from Jan 2016 | 4118 | 28 | 30.44 | 0.92 | 328% | 4 | pass | passed |
| Same, seed 7 | 4126 | 16 | 31.98 | 0.5 | 468% | 3 | pass | passed |
| Same, seed 42 | 4100 | 24 | 31.71 | 0.757 | 376% | 3 | pass | passed |
| Deaths 25% above ONS | 3923 | 17 | 28.85 | 0.589 | 174% | 4 | pass | passed |
| Deaths 20% below ONS | 4099 | 26 | 30.79 | 0.844 | 335% | 5 | pass | passed |
| Gilt curves from Jan 2021 (includes the 2022 gilt shock) | 4118 | 28 | 30.44 | 0.92 | 345% | 4 | pass | passed |

The risk appetite is 150%; the regulator's minimum is 100%. Solvency stayed above the appetite in every run.

## Limits
* No real claims experience: A/E is against a simulated world built from the same public tables.
* Prices sit above the market; the pricing study publishes why.
* Few deaths in five years of a young book, so A/E is uncertain: it is shown across three seeds for that reason.
