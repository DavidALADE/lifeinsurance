"""The reinsurance programme (build plan section 19): which share of each policy the reinsurer takes.

Two kinds of treaty, both ILLUSTRATIVE terms, not quotes from a reinsurer:

    quota share   the reinsurer takes the same share of every policy's premiums and claims
    surplus       on top, the reinsurer takes all of any single life's cover above a retention, so one large claim
                  can't move solvency much

For a policy with sum assured S, quota share q and retention R (None for no surplus), the reinsurer's share is

    share = 1 - (1 - q) x min(1, R / S)

so a policy at or below the retention is ceded at q, and one above it keeps only (1 - q) x R of its cover.
Premiums received and claims paid are ceded at each policy's share; the reinsurer pays a commission on the premiums
it receives. A change of treaty applies to the whole book from the date it is signed: the company pays the reinsurer
its extra share of the reserves on the in-force policies at the company's own valuation (or is paid back, if the
share falls). Real treaties on in-force business are priced by negotiation; this is the simplest fair rule.
"""

from __future__ import annotations

from typing import Any

DEFAULT_TREATY: dict[str, Any] = {"id": "ILLUSTRATIVE-QS-50", "quota_share": 0.50, "retention_gbp": None,
                                  "reinsurance_commission": 0.10}
MAX_QUOTA_SHARE = 0.80  # an illustrative limit: a reinsurer wants the company to keep some of every risk
# The options the yearly review compares: quota shares, each with and without a surplus retention.
REVIEW_QUOTA_SHARES = (0.50, 0.60, 0.70, 0.80)
REVIEW_RETENTIONS = (None, 500_000)
STEP_QUOTA_SHARE = 0.20  # "reinsure more" on the capital ladder: the quota share goes up 20 points


def treaty_id(q: float, retention: float | None) -> str:
    return f"ILLUSTRATIVE-QS-{round(q * 100)}" + (f"+SURPLUS-{round(retention / 1000)}K" if retention else "")


def make_treaty(q: float, retention: float | None = None) -> dict[str, Any]:
    q = round(min(MAX_QUOTA_SHARE, max(0.0, q)), 4)
    return {"id": treaty_id(q, retention), "quota_share": q, "retention_gbp": retention,
            "reinsurance_commission": DEFAULT_TREATY["reinsurance_commission"]}


def share(sum_assured: float, treaty: dict[str, Any] | None = None) -> float:
    """The reinsurer's share of a policy with this sum assured."""
    t = treaty or DEFAULT_TREATY
    q, r = t["quota_share"], t.get("retention_gbp")
    if not r or sum_assured <= r:
        return q
    return 1 - (1 - q) * r / sum_assured


def review_options() -> list[dict[str, Any]]:
    return [make_treaty(q, r) for q in REVIEW_QUOTA_SHARES for r in REVIEW_RETENTIONS]
