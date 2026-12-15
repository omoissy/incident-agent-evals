from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from incident_agent.provenance import (
    HASHED_FILES,
    NOT_HASHED,
    Manifest,
    build_manifest,
    changed_factors,
    comparability_issues,
)
from incident_agent.report import render_report
from incident_agent.suite import execute


def test_every_module_is_hashed_or_says_why_not(root: Path) -> None:
    package = root / "src" / "incident_agent"
    modules = {path.name for path in package.glob("*.py")}
    hashed = {Path(relative).name for relative in HASHED_FILES}
    assert not hashed & set(NOT_HASHED), "a module is both hashed and excused"
    assert modules - hashed - set(NOT_HASHED) == set(), "add the new module to a hashed bundle or to NOT_HASHED"
    assert set(NOT_HASHED) - modules == set(), "NOT_HASHED names a module that no longer exists"


def _copy(root: Path, target: Path) -> Path:
    shutil.copytree(root / "src", target / "src")
    shutil.copytree(root / "fixtures", target / "fixtures")
    return target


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


@pytest.mark.parametrize(
    ("relative", "factor"),
    [
        ("src/incident_agent/llm.py", "model"),
        ("src/incident_agent/messages.py", "model"),
        ("src/incident_agent/judge.py", "judge"),
        ("src/incident_agent/policy.py", "prompt"),
        ("src/incident_agent/tools.py", "tools"),
        ("src/incident_agent/suite.py", "grader"),
        ("src/incident_agent/fixtures.py", "grader"),
    ],
)
def test_editing_a_behavior_module_names_a_factor(root: Path, tmp_path: Path, relative: str, factor: str) -> None:
    before = _manifest(root)
    edited = _copy(root, tmp_path)
    with (edited / relative).open("a", encoding="utf-8") as handle:
        handle.write("\n# edited\n")
    after = _manifest(edited)
    assert changed_factors(before, after) == [factor]


def test_an_llm_change_is_not_reported_as_nothing_changed(root: Path, tmp_path: Path) -> None:
    edited = _copy(root, tmp_path)
    llm = edited / "src" / "incident_agent" / "llm.py"
    llm.write_text(llm.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    reference = execute(root, prompt_version="v2", capture_git=False, created_at="t")
    current = execute(root, prompt_version="v2", capture_git=False, created_at="t")
    current = type(current)(**{**current.__dict__, "manifest": _manifest(edited)})
    text = render_report(reference, current, left_label="baseline", right_label="current", title="t")
    assert "No tracked component changed" not in text
    assert "Model code changed" in text


def test_a_manifest_without_model_or_judge_hashes_is_not_comparable(root: Path) -> None:
    current = _manifest(root)
    old = type(current)(**{**current.__dict__, "model_hash": None, "judge_hash": None})
    assert "a manifest has no model or judge source hash; freeze a new baseline" in comparability_issues(old, current)
