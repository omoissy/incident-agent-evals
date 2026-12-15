"""The committed comparison in results/ must match what the code produces now."""

from __future__ import annotations

from pathlib import Path

from incident_agent.cli import main

# These rows say when and from which tree the file was made, not what the code does.
RUN_IDENTITY_ROWS = ("| git sha |", "| git dirty |", "| created |")


def _behavior_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if not line.startswith(RUN_IDENTITY_ROWS)]


def test_committed_v1_vs_v2_matches_a_fresh_compare(root: Path, tmp_path: Path) -> None:
    fresh = tmp_path / "v1-vs-v2.md"
    assert main(["--root", str(root), "compare", "--left", "v2", "--right", "v1", "--report", str(fresh)]) == 0
    committed = (root / "results" / "v1-vs-v2.md").read_text(encoding="utf-8")
    assert _behavior_lines(committed) == _behavior_lines(fresh.read_text(encoding="utf-8")), (
        "results/v1-vs-v2.md is stale: regenerate it from a clean checkout with "
        "incident-eval compare --left v2 --right v1 --report results/v1-vs-v2.md"
    )


def test_committed_v1_vs_v2_came_from_a_clean_tree(root: Path) -> None:
    committed = (root / "results" / "v1-vs-v2.md").read_text(encoding="utf-8")
    assert "| git dirty | no | no |" in committed
