"""Confidence intervals, pass^k, and the reliability command."""

from __future__ import annotations

import random
from dataclasses import replace
from pathlib import Path

import pytest

from incident_agent.cli import main
from incident_agent.reliability import measure
from incident_agent.report import render_report
from incident_agent.stats import (
    bootstrap_mean,
    paired_bootstrap_delta,
    pass_hat_k,
    pass_k_curve,
    wilson,
)
from incident_agent.suite import SuiteRun, execute


def _flip(run: SuiteRun, failing: set[str]) -> SuiteRun:
    cases = [replace(case, passed=case.incident_id not in failing) for case in run.cases]
    return replace(run, cases=cases)


def test_pass_hat_k_is_the_combinatorial_estimate() -> None:
    assert pass_hat_k(5, 5, 5) == 1.0
    assert pass_hat_k(4, 5, 1) == pytest.approx(0.8)
    assert pass_hat_k(4, 5, 2) == pytest.approx(0.6)  # C(4,2)/C(5,2) = 6/10
    assert pass_hat_k(4, 5, 5) == 0.0
    with pytest.raises(ValueError):
        pass_hat_k(6, 5, 1)
    with pytest.raises(ValueError):
        pass_hat_k(1, 5, 6)


def test_pass_k_curve_falls_for_a_flaky_case_and_stays_flat_otherwise() -> None:
    curve = pass_k_curve({"steady": 4, "flaky": 2}, trials=4)
    assert curve[1] == pytest.approx((1 + 0.5) / 2)
    assert curve[2] == pytest.approx((1 + 1 / 6) / 2)
    assert curve[4] == pytest.approx(0.5)
    assert list(curve.values()) == sorted(curve.values(), reverse=True)


def test_wilson_matches_known_values_and_never_collapses_at_the_edges() -> None:
    perfect = wilson(20, 20)
    assert perfect.estimate == 1.0 and perfect.high == 1.0
    assert perfect.low == pytest.approx(0.8389, abs=1e-3)
    low = wilson(4, 20)
    assert low.low == pytest.approx(0.0807, abs=1e-3)
    assert low.high == pytest.approx(0.4160, abs=1e-3)
    assert wilson(0, 20).low == 0.0
    with pytest.raises(ValueError):
        wilson(3, 0)


def test_bootstrap_is_seeded_and_covers_the_mean() -> None:
    values = [1.0] * 12 + [0.0] * 8
    first = bootstrap_mean(values, resamples=2000)
    assert first == bootstrap_mean(values, resamples=2000)
    assert first.estimate == pytest.approx(0.6)
    assert first.low < first.estimate < first.high
    assert bootstrap_mean([1.0] * 20, resamples=500).low == 1.0


def test_paired_delta_keeps_pairs_together() -> None:
    rng = random.Random(1)
    base = {f"c{i}": rng.random() for i in range(30)}
    shifted = {key: value + 0.1 for key, value in base.items()}
    delta = paired_bootstrap_delta(base, shifted, resamples=2000)
    # Every pair moves by exactly 0.1, so a paired interval has no width at all.
    assert delta.low == pytest.approx(0.1) and delta.high == pytest.approx(0.1)
    with pytest.raises(ValueError):
        paired_bootstrap_delta({"a": 1.0}, {"b": 1.0})


def test_report_prints_the_uncertainty_table(root: Path) -> None:
    left = execute(root, prompt_version="v2", capture_git=False, created_at="t")
    right = execute(root, prompt_version="v1", capture_git=False, created_at="t")
    text = render_report(left, right, left_label="v2", right_label="v1", title="t")
    assert "## Uncertainty" in text
    assert "| pass rate | 1.000 [0.839, 1.000] | 0.200 [0.081, 0.416] | -0.800 [-0.950, -0.600] |" in text
    assert "| mean score | 1.000 [1.000, 1.000] | 0.711 [0.622, 0.800] | -0.289 [-0.378, -0.200] |" in text


def test_measure_counts_passes_per_case_and_flags_flaky_ones(root: Path) -> None:
    run = execute(root, prompt_version="v2", capture_git=False, created_at="t")
    runs = [run, _flip(run, {"inc-001"}), _flip(run, {"inc-001", "inc-002"})]
    result = measure(runs)
    assert result.passes["inc-001"] == 1 and result.passes["inc-002"] == 2
    assert result.flaky == ["inc-001", "inc-002"]
    assert result.always_fail == []
    assert result.curve[1] == pytest.approx((18 + 1 / 3 + 2 / 3) / 20)
    assert result.curve[3] == pytest.approx(18 / 20)
    with pytest.raises(ValueError):
        measure([run, replace(run, cases=run.cases[:-1])])


def test_reliability_command_on_the_mock_is_flat(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INCIDENT_AGENT_PROVIDER", "mock")
    out = tmp_path / "rel.md"
    assert main(["--root", str(root), "reliability", "--prompt", "v1", "--trials", "3", "--report", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "pass^1=0.200" in printed and "pass^3=0.200" in printed and "flaky: none" in printed
    assert "| 3 | 0.200 |" in out.read_text(encoding="utf-8")
    assert main(["--root", str(root), "reliability", "--trials", "0"]) == 2
