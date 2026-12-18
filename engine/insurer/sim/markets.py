"""Interest-rate scenarios built from Bank of England gilt spot curves.

Two kinds, both reproducible:

* historical: replay the real month-end curves in order from a start month
  (default January 2016, so a run lives through the 2022 rate rise);
* bootstrap:  start from the latest real curve and add month-on-month curve
  changes drawn at random (with a seed) from the real history.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..data import gilt_curves


def interpolate(curve: dict[int, float], t: float) -> float:
    ks = sorted(curve)
    if t <= ks[0]:
        return curve[ks[0]]
    if t >= ks[-1]:
        return curve[ks[-1]]
    lo = max(k for k in ks if k <= t)
    hi = min(k for k in ks if k >= t)
    return curve[lo] if lo == hi else curve[lo] + (curve[hi] - curve[lo]) * (t - lo) / (hi - lo)


@dataclass
class RateScenario:
    kind: str = "historical"
    start: str = "2016-01"
    seed: int = 1
    _i: int = 0
    _rng: random.Random = field(init=False, repr=False)
    _current: dict[int, float] = field(init=False, repr=False)
    _source_month: str = field(init=False, default="")

    def __post_init__(self):
        if self.kind not in ("historical", "bootstrap"):
            raise ValueError("rates must be 'historical' or 'bootstrap'")
        self._rng = random.Random(self.seed * 104729 + 3)
        curves = gilt_curves()
        if self.kind == "historical":
            self._i = next((i for i, (d, _) in enumerate(curves) if d[:7] >= self.start), 0)
            self._source_month, self._current = curves[self._i]
        else:
            self._source_month, self._current = curves[-1]

    @property
    def curve(self) -> dict[int, float]:
        return dict(self._current)

    @property
    def label(self) -> str:
        return f"{self.kind}:{self._source_month}"

    def step(self) -> dict[int, float]:
        curves = gilt_curves()
        if self.kind == "historical":
            self._i = (self._i + 1) % len(curves)  # wraps round if a run outlasts the history
            self._source_month, self._current = curves[self._i]
        else:
            j = self._rng.randrange(1, len(curves))
            (_, a), (d, b) = curves[j - 1], curves[j]
            self._current = {m: max(-0.01, self._current[m] + b[m] - a[m]) for m in self._current}
            self._source_month = f"change of {d[:7]}"
        return self.curve
