# Data

## census_seed.csv

Counts of people in England aged 16 to 64 by region, sex, age band, general
health and occupation, built from the **ONS Census 2021 public microdata
teaching sample, England and Wales** (a 1% sample of anonymised person records).

- Source: Office for National Statistics,
  https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/datasets/publicmicrodatateachingsampleenglandandwalescensus2021
- Licence: Open Government Licence v3.0. Contains public sector information licensed under the Open Government Licence v3.0.
- File used: `upload-publicmicrodatateachingsample.csv`, SHA-256 `22b463cd…74f6d` (downloaded 18 Dec 2026).
- Rebuild and check it yourself: `python scripts/build_census_seed.py --check`

Code meanings used by the simulation (from the Census 2021 variable
definitions; please open an issue if you find one is wrong):

| Column | Codes |
| --- | --- |
| `region` | ONS region codes E12000001 (North East) to E12000009 (South West) |
| `sex` | 1 Female, 2 Male |
| `resident_age_7d` | 2: 16 to 24, 3: 25 to 34, 4: 35 to 44, 5: 45 to 54, 6: 55 to 64 |
| `health_in_general` | 1 Very good, 2 Good, 3 Fair, 4 Bad, 5 Very bad |
| `occupation_10a` | SOC 2020 major groups 1 to 9; -8 not in employment |

Everything the population generator adds on top of these counts (deprivation
decile, smoking, BMI, conditions, non-disclosure) is still illustrative.

## ons_life_table_england.csv

qx by single year of age (0 to 100) for males and females from the **ONS
National life tables, England, 2023 to 2025** (OGL v3.0).
File `nlte198020233.xlsx`, sheet `2023-2025`, SHA-256 `fc3e7f0b…c6efd`.
Rebuild: `python scripts/build_life_table.py --check`.

## imd_mortality_multipliers.csv

Life expectancy at birth by IMD 2019 decile and sex, 2017 to 2019, from **ONS
Health state life expectancies by Index of Multiple Deprivation, England**
(OGL v3.0, SHA-256 `5c5f3ff9…9d94`), and the multiplier on national 2017-2019
death rates that reproduces it. Assumes the multiplier is the same at every
age. Rebuild: `python scripts/build_deprivation.py --check`.

## nhanes_hazard_ratios.csv

Hazard ratios for smoking, BMI bands, diabetes, high blood pressure, heart
attack, cancer and asthma, fitted on **NHANES 1999-2018 linked to US deaths
through 2019** (CDC/NCHS, US public domain): 47,410 adults aged 18 to 79,
5,426 deaths. Poisson model, unweighted. Every source file's SHA-256 is in
`nhanes_manifest.json`. Refit: `pip install numpy pandas`, then
`python scripts/fit_nhanes_hazards.py --download DIR` and
`python scripts/fit_nhanes_hazards.py --data DIR --check`.

The simulation uses these only as relative effects and rescales them so the
average death rate of census-shaped people of each sex and age band matches
the ONS table. Depression has no factor (the NHANES depression module does
not cover every cycle).

## life_cover_holding.csv

Share of UK adults holding life insurance by sex, age band and IMD decile,
from the **FCA Financial Lives 2024 survey**, data tables volume 3, sheet
"ProductHolding" (OGL v3.0, SHA-256 `1dd58f14…289e`). Only deciles 1 and 10
are published; 2 to 9 are interpolated and marked so. Used to shape who
applies. Rebuild: `python scripts/build_buyer_mix.py --check`.

## boe_gilt_spot_curves.csv

**Bank of England** UK nominal government liability spot curve, month ends
January 2016 to November 2026, maturities 1 to 25 years, percent as published
(`glcnominalmonthedata.zip`, SHA-256 `0888b430…fc76`; Bank of England terms at
https://www.bankofengland.co.uk/legal). The Bank republishes this file monthly,
so the pinned hash changes when you rebuild with later months.
Rebuild: `python scripts/build_yield_curves.py --check`.
