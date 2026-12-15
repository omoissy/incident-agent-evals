"""Property tests for the statistics and the manifest hashes."""

from __future__ import annotations

import random
import shutil
import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from incident_agent.hashutil import group_hash
from incident_agent.provenance import HASHED_FILES, NOT_HASHED, Manifest, build_manifest, changed_factors
from incident_agent.stats import bootstrap_mean, paired_bootstrap_delta, pass_hat_k, pass_k_curve, wilson

ROOT = Path(__file__).resolve().parents[1]


@st.composite
def counts(draw: st.DrawFn) -> tuple[int, int]:
    total = draw(st.integers(min_value=1, max_value=500))
    return draw(st.integers(min_value=0, max_value=total)), total


@given(counts())
def test_wilson_interval_is_ordered_and_inside_zero_one(value: tuple[int, int]) -> None:
    passed, total = value
    interval = wilson(passed, total)
    assert 0.0 <= interval.low <= interval.estimate <= interval.high <= 1.0


@given(counts())
def test_wilson_is_symmetric_between_passes_and_failures(value: tuple[int, int]) -> None:
    passed, total = value
    passes, failures = wilson(passed, total), wilson(total - passed, total)
    assert passes.low == pytest.approx(1 - failures.high, abs=1e-12)


@given(counts())
def test_wilson_lower_bound_rises_with_each_extra_pass(value: tuple[int, int]) -> None:
    passed, total = value
    if passed < total:
        assert wilson(passed + 1, total).low >= wilson(passed, total).low


scores = st.lists(st.floats(min_value=0, max_value=1, allow_nan=False), min_size=1, max_size=30)


@settings(max_examples=60, deadline=None)
@given(scores)
def test_bootstrap_interval_stays_within_the_data(values: list[float]) -> None:
    interval = bootstrap_mean(values, resamples=200)
    assert min(values) - 1e-12 <= interval.low <= interval.high <= max(values) + 1e-12
    assert bootstrap_mean(values, resamples=200) == interval


@settings(max_examples=60, deadline=None)
@given(st.dictionaries(st.text(min_size=1, max_size=4), st.tuples(scores.map(lambda v: v[0]), st.floats(0, 1))))
def test_swapping_runs_negates_the_paired_delta(pairs: dict[str, tuple[float, float]]) -> None:
    if not pairs:
        return
    left = {case: values[0] for case, values in pairs.items()}
    right = {case: values[1] for case, values in pairs.items()}
    forward = paired_bootstrap_delta(left, right, resamples=200)
    backward = paired_bootstrap_delta(right, left, resamples=200)
    assert forward.estimate == pytest.approx(-backward.estimate, abs=1e-12)
    assert forward.low == pytest.approx(-backward.high, abs=1e-12)
    assert forward.high == pytest.approx(-backward.low, abs=1e-12)


@st.composite
def trials(draw: st.DrawFn) -> tuple[int, int]:
    total = draw(st.integers(min_value=1, max_value=30))
    return draw(st.integers(min_value=0, max_value=total)), total


@given(trials())
def test_pass_hat_k_falls_as_k_grows_and_matches_the_ends(value: tuple[int, int]) -> None:
    passes, total = value
    curve = [pass_hat_k(passes, total, k) for k in range(1, total + 1)]
    assert curve[0] == pytest.approx(passes / total)
    assert all(0.0 <= point <= 1.0 for point in curve)
    assert all(later <= earlier for earlier, later in zip(curve, curve[1:], strict=False))
    assert curve[-1] == (1.0 if passes == total else 0.0)


@given(st.integers(min_value=1, max_value=12), st.data())
def test_pass_k_curve_never_rises(total: int, data: st.DataObject) -> None:
    by_case = data.draw(st.dictionaries(st.text(min_size=1, max_size=3), st.integers(0, total), min_size=1))
    curve = pass_k_curve(by_case, total)
    values = [curve[k] for k in range(1, total + 1)]
    assert all(later <= earlier + 1e-12 for earlier, later in zip(values, values[1:], strict=False))


hex_digest = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)


@given(st.dictionaries(st.text(min_size=1, max_size=10), hex_digest, min_size=1, max_size=8), st.randoms())
def test_group_hash_ignores_order_and_sees_every_digest(files: dict[str, str], rng: random.Random) -> None:
    items = list(files.items())
    rng.shuffle(items)
    assert group_hash(dict(items)) == group_hash(files)
    name = items[0][0]
    changed = dict(files)
    changed[name] = ("0" if files[name][0] != "0" else "1") + files[name][1:]
    assert group_hash(changed) != group_hash(files)


def _manifest(root: Path) -> Manifest:
    return build_manifest(
        root,
        prompt_version="v2",
        model="mock-deterministic",
        model_version="1",
        split="eval",
        judge_enabled=False,
        created_at="t",
        capture_git=False,
    )


FACTOR_OF = {
    **dict.fromkeys(("policy.py", "prompts.py", "rubric.py", "agent.py"), "prompt"),
    **dict.fromkeys(("tools.py", "world.py"), "tools"),
    **dict.fromkeys(("graders.py", "schema.py", "fixtures.py", "suite.py"), "grader"),
    **dict.fromkeys(("llm.py", "messages.py"), "model"),
    "judge.py": "judge",
}
REFERENCE = _manifest(ROOT)


@settings(max_examples=40, deadline=None)
@given(st.sampled_from(sorted(HASHED_FILES)), st.data())
def test_any_byte_flip_in_a_hashed_module_names_its_factor(relative: str, data: st.DataObject) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch)
        shutil.copytree(ROOT / "src", copy / "src")
        shutil.copytree(ROOT / "fixtures", copy / "fixtures")
        target = copy / relative
        raw = bytearray(target.read_bytes())
        index = data.draw(st.integers(min_value=0, max_value=len(raw) - 1))
        raw[index] ^= data.draw(st.integers(min_value=1, max_value=255))
        target.write_bytes(bytes(raw))
        assert changed_factors(REFERENCE, _manifest(copy)) == [FACTOR_OF[Path(relative).name]]


def test_factor_table_covers_every_hashed_module() -> None:
    assert {Path(relative).name for relative in HASHED_FILES} == set(FACTOR_OF)
    assert not set(FACTOR_OF) & set(NOT_HASHED)
