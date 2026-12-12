"""Repeat a suite and measure how often each case passes every time."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from incident_agent.stats import pass_k_curve
from incident_agent.suite import SuiteRun


@dataclass(frozen=True)
class Reliability:
    trials: int
    passes: dict[str, int]
    curve: dict[int, float]

    @property
    def flaky(self) -> list[str]:
        """Cases that passed in some trials and failed in others."""
        return sorted(case for case, c in self.passes.items() if 0 < c < self.trials)

    @property
    def always_fail(self) -> list[str]:
        return sorted(case for case, c in self.passes.items() if c == 0)


def measure(runs: Sequence[SuiteRun]) -> Reliability:
    if not runs:
        raise ValueError("need at least one run")
    ids = [case.incident_id for case in runs[0].cases]
    for run in runs[1:]:
        if [case.incident_id for case in run.cases] != ids:
            raise ValueError("every trial must score the same cases in the same order")
    passes = {case_id: 0 for case_id in ids}
    for run in runs:
        for case in run.cases:
            passes[case.incident_id] += int(case.passed)
    return Reliability(trials=len(runs), passes=passes, curve=pass_k_curve(passes, len(runs)))


def render(result: Reliability, *, prompt: str, model: str) -> str:
    lines = [
        "# Incident agent reliability",
        "",
        f"Prompt {prompt}, model {model}, {result.trials} trial(s) of {len(result.passes)} cases.",
        "",
        "| k | pass^k |",
        "| --- | --- |",
    ]
    lines.extend(f"| {k} | {value:.3f} |" for k, value in result.curve.items())
    lines.extend(
        [
            "",
            f"Flaky cases (passed some trials, not all): {', '.join(result.flaky) or 'none'}.",
            f"Cases that failed every trial: {', '.join(result.always_fail) or 'none'}.",
            "",
            "pass^k is the chance that k fresh trials of a case all pass, estimated as C(c, k) / C(n, k)",
            "from c passes in n trials and averaged over cases. A deterministic model gives a flat curve.",
            "",
        ]
    )
    return "\n".join(lines)
