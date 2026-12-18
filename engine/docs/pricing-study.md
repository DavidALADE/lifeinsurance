# Pricing study: why our prices sit above the market

Build plan section 1 (approved by David, 18 Dec 2026). Question: how close can
a life insurer get to market prices using **open data only**, and what is left
over?

Example throughout: a 30-year-old non-smoker, £250,000 of level cover for 25
years, monthly premium. Published UK examples for this case run from about
£6.50 to £15 a month.

## Result

| Step | Basis | Evidence | Price a month |
| --- | --- | --- | --- |
| 0 | Whole English population | ONS national life table, England 2023-25 | £39.63 |
| 1 | People accepted at standard rates | Our underwriting manual, NHANES hazard ratios, ONS deprivation multipliers (`ONS-2023-25-STD`) | £32.59 |
| 2 | ...who look like people who actually buy cover | FCA Financial Lives 2024 (`ONS-2023-25-BUY`, now the default) | **£30.77** |
| - | Market examples | Money to the Masses, WeCovr | £6.50 to £15 |

Smoker price for the same case: £70.97, £81.15, then £76.64.

## Step 2: who buys life cover

The FCA Financial Lives 2024 survey (17,950 UK adults, May 2024) publishes
the share of adults holding life insurance by group. Data tables volume 3,
sheet "ProductHolding", row "Life insurance":

| Group | Holds life cover |
| --- | --- |
| Aged 18-24 / 25-34 / 35-44 / 45-54 / 55-64 | 9% / 26% / 40% / 43% / 32% |
| Men / women | 29% / 27% |
| Most deprived tenth of areas (IMD decile 1) | 19% |
| Least deprived tenth (IMD decile 10) | 33% |

`scripts/build_buyer_mix.py` downloads the workbook (SHA-256 pinned) and writes
`insurer/data/life_cover_holding.csv`. The simulated world now sends applicants
in these proportions: census-shaped people, kept in proportion to how often
people like them hold cover. Applicants become about three years older on
average and noticeably less deprived.

Rerunning the standard-lives study on these applicants gives standard
non-smokers at **0.704x** the population death rate (was 0.745x) and smokers
at 1.77x (was 1.87x). Stable across seeds 42, 7 and 99 (selection 0.840 to
0.842, smoker factor 2.51 to 2.52).

Assumptions we state openly:

* Holding is used for buying. Holding includes old policies; the FCA does not
  publish new sales by group.
* The FCA publishes only IMD deciles 1 and 10. Deciles 2 to 9 are a straight
  line between them.
* Age, sex and deprivation are treated as independent effects. The FCA does
  not publish the joint table.

## Is it safe? Five-year runs

100 applicants a month, gilt curves replayed from January 2016, yearly basis
review signed by the simulated Chief Actuary. The starting basis is now also
signed in the ledger (`basis.adopted`, labelled simulated reviewer).

| Run | Lowest solvency ratio | Gates A and B |
| --- | --- | --- |
| Old default: standard-lives price, whole-population applicants, seed 1 | 1.45x | pass |
| New default: buyer price, buyer applicants, seed 1 | 2.63x | pass |
| New default, seed 2 | 4.37x | pass |
| New default, seed 3 | 1.75x | pass |
| Stress: buyer price, but whole-population applicants turn up, seed 1 | 1.24x | pass |

All runs stay above 100%. The risk appetite is 150%; the stress run falls
below it, which is the warning sign we would expect if the buyer assumption
were wrong. With only 20 to 27 deaths in five years, solvency moves a lot
from seed to seed; that is real small-book volatility, not a bug.

Reproduce: `python -m insurer company --years 5` (add `--seed`, `--basis`,
`--applicants census`).

## What is left: the gap open data cannot close

To charge £6.50 to £15, the rating formula would need insured death rates of
about **18% to 41%** of the population rate, against the **84%** our open
evidence supports. (Same interest of 3% and loading of 1.35; the loading
alone accounts for a third of the premium.)

Two effects explain most of that gap in practice, and neither has open UK data:

1. **Insured-lives experience.** UK insurers price from the CMI's term
   assurance tables (the "16" series, built on 2015-2018 data). Those tables
   and their comparison with population mortality are available only to CMI
   subscribers, so we cannot use or publish them.
2. **Early-year selection.** People who have just passed underwriting die
   far less than the same people later on. The nearest open evidence is the
   US Society of Actuaries 2015 VBT (table 3269, male non-smoker, freely
   downloadable at mort.soa.org): averaged over issue ages 25 to 55, the
   select rate is 24% of the ultimate rate in year 1, 45% in year 5, 61% in
   year 10 and 99% in year 25, or 67% on average over a 25-year term.

We **do not** apply the VBT select effect. In our simulated world, health is
fixed at application and never wears off, so underwriting selection already
lasts the whole term. Applying a select discount on top would price for a
benefit the world never delivers. The honest reading is the opposite: a
real book's advantage wears off, so if anything our world flatters later
years.

So the decision on this section is to publish the gap rather than invent a
number to close it. Our quotes stay at about two to five times market prices,
and this page says why.

## Sources

* FCA, Financial Lives 2024 survey, data tables volume 3 (product
  ownership). Open Government Licence v3.0.
  https://www.fca.org.uk/financial-lives/financial-lives-2024-survey
* ONS, National life tables, England, 2023-2025. OGL v3.0.
* ONS, Health state life expectancies by IMD, England, 2017-2019. OGL v3.0.
* CDC/NCHS, NHANES 1999-2018 linked mortality through 2019. US public domain.
* Society of Actuaries, 2015 Valuation Basic Table, table 3269
  (https://mort.soa.org/data/t3269.xml, SHA-256 `82fb798e…081e`), cited for
  comparison only; not used in pricing.
* CMI, term assurance "16" series tables: named, not used (subscriber only).
