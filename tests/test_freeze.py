"""freeze writes a baseline only from a clean git checkout."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from incident_agent.cli import main


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def checkout(root: Path, tmp_path: Path) -> Path:
    target = tmp_path / "repo"
    shutil.copytree(root / "src", target / "src")
    shutil.copytree(root / "fixtures", target / "fixtures")
    return target


def _freeze(checkout: Path, out: Path) -> int:
    return main(["--root", str(checkout), "freeze", "--prompt", "v2", "--split", "eval", "--out", str(out)])


def test_freeze_refuses_a_tree_that_is_not_a_git_checkout(
    checkout: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "baseline.json"
    assert _freeze(checkout, out) == 2
    assert "is not a git checkout" in capsys.readouterr().err
    assert not out.exists()


def test_freeze_refuses_uncommitted_changes_and_accepts_a_clean_tree(
    checkout: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(checkout, "init", "-q")
    _git(checkout, "add", "-A")
    _git(checkout, "commit", "-q", "-m", "snapshot")
    out = tmp_path / "baseline.json"

    llm = checkout / "src" / "incident_agent" / "llm.py"
    llm.write_text(llm.read_text(encoding="utf-8") + "\n# uncommitted\n", encoding="utf-8")
    assert _freeze(checkout, out) == 2
    assert "has uncommitted changes" in capsys.readouterr().err
    assert not out.exists()

    _git(checkout, "checkout", "--", ".")
    assert _freeze(checkout, out) == 0
    manifest = json.loads(out.read_text(encoding="utf-8"))["manifest"]
    assert manifest["git_dirty"] is False
