"""Export the signed rating basis from the simulation engine to the website.

The website must quote exactly what the simulated company's Pricing agent
would charge. So the price is not recalculated from a copy of the numbers:
this script reads the basis and the ONS life table straight from the engine
(github.com/DavidALADE/Claud_works) and writes site/data/rating-basis.json.

Usage: PYTHONPATH=/path/to/Claud_works python scripts/build_basis.py
"""

from __future__ import annotations

import json
from pathlib import Path

from insurer.orchestrator import Orchestrator
from insurer.data import life_table
from insurer.limits import LIMITS

OUT = Path(__file__).resolve().parents[1] / "site" / "data" / "rating-basis.json"


def build() -> dict:
    basis = Orchestrator().basis  # the basis the company quotes on by default, as signed
    table = life_table()
    ages = sorted(table["M"])
    assert ages == list(range(ages[0], ages[-1] + 1)), "life table must have every age"
    return {
        "basis": dict(basis),
        "source": "ONS national life tables, England, 2023 to 2025 (Open Government Licence v3.0)",
        "engine": "https://github.com/DavidALADE/Claud_works/blob/main/insurer/agents/pricing.py",
        "qx_male": [table["M"][a] for a in ages],
        "qx_female": [table["F"][a] for a in ages],
        "min_monthly_premium": 5.00,
        "limits": {
            "min_entry_age": LIMITS.min_entry_age,
            "max_entry_age": LIMITS.max_entry_age,
            "min_term_years": LIMITS.min_term_years,
            "max_term_years": LIMITS.max_term_years,
            "max_expiry_age": LIMITS.max_expiry_age,
            "min_sum_assured": 10_000,
            "max_sum_assured": LIMITS.max_sum_assured,
            "auto_accept_max_sum_assured": LIMITS.auto_accept_max_sum_assured,
        },
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print(f"wrote {OUT}")
