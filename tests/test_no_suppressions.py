"""Lint and type findings are fixed in the code, never silenced inline."""

from __future__ import annotations

import re
from pathlib import Path

SUPPRESSION = re.compile(r"#\s*(noqa|type:\s*ignore|pragma:\s*no\s*cover)", re.IGNORECASE)


def test_no_inline_suppressions(root: Path) -> None:
    this_file = Path(__file__).resolve()
    found = [
        f"{path.relative_to(root)}:{number}: {line.strip()}"
        for folder in ("src", "tests")
        for path in sorted((root / folder).rglob("*.py"))
        if path.resolve() != this_file
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if SUPPRESSION.search(line)
    ]
    assert found == []
