"""Uncertainty and reliability for a 20-case suite.

Twenty cases is a small sample. A pass rate of 0.20 on twenty cases is compatible with a
wide range of true rates, so the report shows a percentile bootstrap interval next to
every rate and a paired interval on every delta. Resampling is by case, and a paired
delta resamples the same case ids for both runs, so the pairing survives the resample.

pass^k (Yao et al., 2024, tau-bench) is the chance that k fresh trials of a case all
pass. From c passes in n trials it is estimated without bias as C(c, k) / C(n, k), then
averaged over cases. A deterministic provider gives pass^k == pass^1; a sampled model
usually does not, which is why a single passing run is weak evidence for a live model.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import comb, sqrt

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 20260312
CONFIDENCE = 0.95


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float

    def text(self) -> str:
        return f"{self.estimate:.3f} [{self.low:.3f}, {self.high:.3f}]"


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile of an already sorted list, q in [0, 1]."""
    if not sorted_values:
        raise ValueError("no values")
    position = q * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * fraction


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def bootstrap_mean(
    values: Sequence[float],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    confidence: float = CONFIDENCE,
) -> Interval:
    """Percentile bootstrap interval for the mean of per-case values."""
    if not values:
        raise ValueError("bootstrap needs at least one value")
    rng = random.Random(seed)
    n = len(values)
    stats = sorted(_mean([values[rng.randrange(n)] for _ in range(n)]) for _ in range(resamples))
    tail = (1 - confidence) / 2
    return Interval(_mean(values), _percentile(stats, tail), _percentile(stats, 1 - tail))


def paired_bootstrap_delta(
    left: Mapping[str, float],
    right: Mapping[str, float],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    confidence: float = CONFIDENCE,
) -> Interval:
    """Interval for mean(right) - mean(left), resampling shared case ids together."""
    ids = sorted(set(left) & set(right))
    if not ids:
        raise ValueError("the two runs share no case ids")
    diffs = [right[case_id] - left[case_id] for case_id in ids]
    return bootstrap_mean(diffs, resamples=resamples, seed=seed, confidence=confidence)


def wilson(passed: int, total: int, *, z: float = 1.959964) -> Interval:
    """Wilson score interval for a pass rate.

    Unlike the bootstrap, it does not collapse to [1, 1] when every case passes: 20/20
    still leaves room for a true failure rate of about 16%.
    """
    if total <= 0:
        raise ValueError("total must be positive")
    if not 0 <= passed <= total:
        raise ValueError("passed must be between 0 and total")
    p = passed / total
    denom = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    # At 0 or all passes the exact bound is 0 or 1; rounding can land just inside it and
    # leave the estimate outside its own interval, so set the exact value.
    low = 0.0 if passed == 0 else max(0.0, center - half)
    high = 1.0 if passed == total else min(1.0, center + half)
    return Interval(p, low, high)


def pass_hat_k(passes: int, trials: int, k: int) -> float:
    """Unbiased estimate that k fresh trials of one case all pass."""
    if not 0 <= passes <= trials:
        raise ValueError("passes must be between 0 and trials")
    if not 1 <= k <= trials:
        raise ValueError("k must be between 1 and the number of trials")
    return comb(passes, k) / comb(trials, k)


def pass_k_curve(passes_by_case: Mapping[str, int], trials: int) -> dict[int, float]:
    """pass^k averaged over cases, for k = 1 .. trials."""
    if not passes_by_case:
        raise ValueError("no cases")
    return {
        k: sum(pass_hat_k(c, trials, k) for c in passes_by_case.values()) / len(passes_by_case)
        for k in range(1, trials + 1)
    }
