"""Standard-lives pricing study: how much lower is the death rate of people
who pass underwriting at standard rates, compared with the whole population?

A real insurer answers this from its own claims history or industry studies.
This company has neither, so the Actuarial Agent uses only published, open
evidence:

* a census-shaped reference sample of applicants (ONS Census 2021 1% sample);
* their DECLARED health, as the company would see it on application forms;
* the published hazard ratios fitted on NHANES linked mortality, rescaled so
  the population average matches the ONS life table (the 18 Dec 2026 choice);
* the deprivation multipliers by IMD decile (ONS life expectancy by decile);
* the company's own underwriting manual, to find who is accepted at standard.

It never looks at anyone's true health or at simulated deaths.

The result is two numbers that fit the rating formula in pricing.py:
`selection` (applied to the population rate) and `smoker_factor`, chosen so
that standard non-smokers and standard smokers are each priced at their own
expected death rate.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any


def study(n: int = 60_000, seed: int = 42, today: str = "2027-01-01", smoker_share: float = 0.13,
          applicants: str = "buyers") -> dict[str, Any]:
    """applicants="buyers" (default): people shaped like UK life-cover holders (FCA Financial
    Lives 2024). applicants="census": the whole population, the 18 Dec 2026 first study."""
    from ..data import imd_multipliers
    from ..sim.world import _band, average_relative_risk, relative_risk
    from ..synth.population import buyer_population, census_population
    from ..limits import LIMITS
    from .sales import age_on
    from .underwriting import manual_rating

    avg, imd = average_relative_risk(), imd_multipliers()
    ratios: dict[bool, list[float]] = {False: [], True: []}
    outcomes: dict[str, int] = {}
    draw = buyer_population if applicants == "buyers" else census_population
    for p in draw(n, seed=seed, today=today):
        a = p.applicant
        age = age_on(a.date_of_birth, today)
        if not LIMITS.min_entry_age <= age <= LIMITS.max_entry_age:
            continue
        d = p.declared
        h = asdict(d)
        h["bmi"] = d.weight_kg / (d.height_cm / 100) ** 2
        outcome, multiplier, _ = manual_rating(h, a.occupation_class)
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        if outcome == "accept" and multiplier == 1.0:
            # expected death rate relative to the ONS population rate for this age and sex
            ratios[d.smoker].append(imd[a.imd_decile][a.sex] * relative_risk(d) / avg[(a.sex, _band(age))])

    ns = sum(ratios[False]) / len(ratios[False])
    sm = sum(ratios[True]) / len(ratios[True])
    smoker_factor = sm / ns
    # pricing.py: non-smoker rate = population x selection / (1 + share x (smoker_factor - 1))
    selection = ns * (1 + smoker_share * (smoker_factor - 1))
    return {
        "reference_sample": n, "seed": seed, "applicants": applicants, "outcomes": outcomes,
        "standard_non_smokers": len(ratios[False]), "standard_smokers": len(ratios[True]),
        "non_smoker_ratio_to_population": round(ns, 3), "smoker_ratio_to_population": round(sm, 3),
        "selection": round(selection, 3), "smoker_factor": round(smoker_factor, 2),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(study(), indent=2))
