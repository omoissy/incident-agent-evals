"""Birth-time identity of a run: versions, source hashes, git SHA, dataset seed.

Hashes are computed when the run starts, not reconstructed from a later tree
unless the caller asks to load a manifest that was written at birth.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from incident_agent.fixtures import fixture_path
from incident_agent.hashutil import file_hash, sha256_text
from incident_agent.prompts import prompt_hash, prompt_text
from incident_agent.versions import (
    DATASET_SEED,
    GRADER_VERSION,
    JUDGE_VERSION,
    SCHEMA_VERSION,
    TOOL_VERSION,
)

POLICY_FILES = (
    "src/incident_agent/policy.py",
    "src/incident_agent/prompts.py",
    "src/incident_agent/rubric.py",
    "src/incident_agent/agent.py",
)
TOOL_FILES = (
    "src/incident_agent/tools.py",
    "src/incident_agent/world.py",
)
GRADER_FILES = (
    "src/incident_agent/graders.py",
    "src/incident_agent/schema.py",
    "src/incident_agent/fixtures.py",
    "src/incident_agent/suite.py",
)
MODEL_FILES = (
    "src/incident_agent/llm.py",
    "src/incident_agent/messages.py",
)
JUDGE_FILES = ("src/incident_agent/judge.py",)
HASHED_FILES = (*POLICY_FILES, *TOOL_FILES, *GRADER_FILES, *MODEL_FILES, *JUDGE_FILES)

# Every other module in src/incident_agent, and why a change to it cannot change a score.
# tests/test_provenance.py fails when a module is in neither list.
NOT_HASHED = {
    "__init__.py": "package marker",
    "__main__.py": "calls the CLI",
    "cli.py": "argument parsing and file output",
    "hashutil.py": "a change to it changes every hash, so it is never silent",
    "provenance.py": "builds the manifest itself",
    "reliability.py": "summarizes finished runs",
    "report.py": "renders finished runs",
    "stats.py": "confidence intervals in reports; the gate does not use them",
    "vally_export.py": "writes an export file from the fixtures",
    "versions.py": "its values are recorded as manifest fields",
}


@dataclass(frozen=True)
class Manifest:
    created_at: str
    git_sha: str | None
    git_dirty: bool | None
    prompt_version: str
    prompt_hash: str
    policy_hash: str
    model: str
    model_version: str
    tool_version: str
    tool_hash: str
    grader_version: str
    grader_hash: str
    judge_version: str
    judge_enabled: bool
    schema_version: str
    dataset_seed: int
    split: str
    fixture_hash: str
    source_hashes: dict[str, str]
    model_hash: str | None = None
    judge_hash: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "created_at": self.created_at,
            "git_sha": self.git_sha,
            "git_dirty": self.git_dirty,
            "prompt_version": self.prompt_version,
            "prompt_hash": self.prompt_hash,
            "policy_hash": self.policy_hash,
            "model": self.model,
            "model_version": self.model_version,
            "tool_version": self.tool_version,
            "tool_hash": self.tool_hash,
            "grader_version": self.grader_version,
            "grader_hash": self.grader_hash,
            "judge_version": self.judge_version,
            "judge_enabled": self.judge_enabled,
            "schema_version": self.schema_version,
            "dataset_seed": self.dataset_seed,
            "split": self.split,
            "fixture_hash": self.fixture_hash,
            "source_hashes": self.source_hashes,
            "model_hash": self.model_hash,
            "judge_hash": self.judge_hash,
        }

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> Manifest:
        return cls(
            created_at=str(payload["created_at"]),
            git_sha=payload.get("git_sha"),
            git_dirty=payload.get("git_dirty"),
            prompt_version=str(payload["prompt_version"]),
            prompt_hash=str(payload["prompt_hash"]),
            policy_hash=str(payload["policy_hash"]),
            model=str(payload["model"]),
            model_version=str(payload["model_version"]),
            tool_version=str(payload["tool_version"]),
            tool_hash=str(payload["tool_hash"]),
            grader_version=str(payload["grader_version"]),
            grader_hash=str(payload["grader_hash"]),
            judge_version=str(payload["judge_version"]),
            judge_enabled=bool(payload["judge_enabled"]),
            schema_version=str(payload["schema_version"]),
            dataset_seed=int(payload["dataset_seed"]),
            split=str(payload["split"]),
            fixture_hash=str(payload["fixture_hash"]),
            source_hashes={str(k): str(v) for k, v in dict(payload["source_hashes"]).items()},
            model_hash=payload.get("model_hash"),
            judge_hash=payload.get("judge_hash"),
        )


def build_manifest(
    root: Path,
    *,
    prompt_version: str,
    model: str,
    model_version: str,
    split: str,
    judge_enabled: bool,
    created_at: str | None = None,
    git_sha: str | None = None,
    git_dirty: bool | None = None,
    capture_git: bool = True,
) -> Manifest:
    source_hashes = {relative: file_hash(root / relative) for relative in HASHED_FILES}
    if capture_git and git_sha is None and git_dirty is None:
        discovered_sha, discovered_dirty = git_state(root)
        git_sha = discovered_sha
        git_dirty = discovered_dirty
    return Manifest(
        created_at=created_at or datetime.now(UTC).replace(microsecond=0).isoformat(),
        git_sha=git_sha,
        git_dirty=git_dirty,
        prompt_version=prompt_version,
        prompt_hash=prompt_hash(prompt_version),
        policy_hash=_policy_hash(root, prompt_version, source_hashes),
        model=model,
        model_version=model_version,
        tool_version=TOOL_VERSION,
        tool_hash=_bundle(source_hashes, TOOL_FILES),
        grader_version=GRADER_VERSION,
        grader_hash=_bundle(source_hashes, GRADER_FILES),
        judge_version=JUDGE_VERSION,
        judge_enabled=judge_enabled,
        schema_version=SCHEMA_VERSION,
        dataset_seed=DATASET_SEED,
        split=split,
        fixture_hash=file_hash(fixture_path(root, split)),
        source_hashes=source_hashes,
        model_hash=_bundle(source_hashes, MODEL_FILES),
        judge_hash=_bundle(source_hashes, JUDGE_FILES),
    )


def _policy_hash(root: Path, prompt_version: str, source_hashes: dict[str, str]) -> str:
    # The selected prompt text is part of the hash so v1 and v2 differ even
    # though they share policy.py. Unused `root` keeps the call site obvious.
    del root
    parts = [prompt_text(prompt_version), _bundle(source_hashes, POLICY_FILES)]
    return sha256_text("\n".join(parts))


def _bundle(source_hashes: dict[str, str], files: tuple[str, ...]) -> str:
    lines = [f"{name}:{source_hashes[name]}" for name in files]
    return sha256_text("\n".join(lines))


def git_state(root: Path) -> tuple[str | None, bool | None]:
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=root,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None, None
    return sha or None, bool(dirty)


def comparability_issues(left: Manifest, right: Manifest) -> list[str]:
    """Reasons two runs cannot support a regression claim.

    Prompt, model, and tools are experimental factors. Fixture set, grader,
    schema, split, and dataset seed are the measurement. If the measurement
    changed, a score delta is not a fair regression.
    """
    issues: list[str] = []
    if left.split != right.split:
        issues.append(f"split differs ({left.split} vs {right.split})")
    if left.fixture_hash != right.fixture_hash:
        issues.append("fixture set hash differs")
    if left.dataset_seed != right.dataset_seed:
        issues.append("dataset seed differs")
    if left.grader_version != right.grader_version or left.grader_hash != right.grader_hash:
        issues.append("grader version or grader source hash differs")
    if left.schema_version != right.schema_version:
        issues.append("decision schema version differs")
    if left.judge_enabled != right.judge_enabled:
        issues.append("judge participation differs; keep the judge off for a gated comparison")
    if None in (left.model_hash, right.model_hash, left.judge_hash, right.judge_hash):
        issues.append("a manifest has no model or judge source hash; freeze a new baseline")
    return issues


def changed_factors(left: Manifest, right: Manifest) -> list[str]:
    """Components whose identity changed. Git SHA is recorded and is not a factor."""
    factors: list[str] = []
    if (
        left.prompt_version != right.prompt_version
        or left.prompt_hash != right.prompt_hash
        or left.policy_hash != right.policy_hash
    ):
        factors.append("prompt")
    if left.model != right.model or left.model_version != right.model_version or left.model_hash != right.model_hash:
        factors.append("model")
    if left.tool_version != right.tool_version or left.tool_hash != right.tool_hash:
        factors.append("tools")
    if left.grader_version != right.grader_version or left.grader_hash != right.grader_hash:
        factors.append("grader")
    if left.fixture_hash != right.fixture_hash or left.dataset_seed != right.dataset_seed:
        factors.append("fixtures")
    if left.judge_version != right.judge_version or left.judge_hash != right.judge_hash:
        factors.append("judge")
    return factors
