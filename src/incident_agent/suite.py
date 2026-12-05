"""Execute a split and serialize the run that a baseline or a diff consumes."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from incident_agent.agent import run_agent
from incident_agent.fixtures import Incident, load_incidents
from incident_agent.graders import Check, grade
from incident_agent.judge import JudgeResult, judge_case
from incident_agent.llm import LLM, build_llm
from incident_agent.provenance import Manifest, build_manifest


@dataclass
class CaseResult:
    incident_id: str
    passed: bool
    checks: list[Check]
    output: dict[str, Any] | None
    error: str
    judge: JudgeResult

    @property
    def passed_checks(self) -> int:
        return sum(1 for check in self.checks if check.passed)

    @property
    def total_checks(self) -> int:
        return len(self.checks)

    def to_json(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "passed": self.passed,
            "passed_checks": self.passed_checks,
            "total_checks": self.total_checks,
            "checks": [check.to_json() for check in self.checks],
            "output": self.output,
            "error": self.error,
            "judge": self.judge.to_json(),
        }

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> CaseResult:
        judge_raw = dict(payload["judge"])
        scores = judge_raw.get("scores")
        return cls(
            incident_id=str(payload["incident_id"]),
            passed=bool(payload["passed"]),
            checks=[
                Check(name=str(item["name"]), passed=bool(item["passed"]), detail=str(item["detail"]))
                for item in payload["checks"]
            ],
            output=payload.get("output"),
            error=str(payload.get("error", "")),
            judge=JudgeResult(
                status=str(judge_raw["status"]),
                version=str(judge_raw.get("version", "")),
                model=str(judge_raw.get("model", "")),
                scores={str(k): int(v) for k, v in scores.items()} if isinstance(scores, dict) else None,
                rationale=str(judge_raw.get("rationale", "")),
                detail=str(judge_raw.get("detail", "")),
            ),
        )


@dataclass
class SuiteRun:
    manifest: Manifest
    cases: list[CaseResult] = field(default_factory=list)

    @property
    def passed_cases(self) -> int:
        return sum(1 for case in self.cases if case.passed)

    @property
    def mean_score(self) -> float:
        if not self.cases:
            return 0.0
        return sum(case.passed_checks / case.total_checks for case in self.cases) / len(self.cases)

    def to_json(self) -> dict[str, Any]:
        return {
            "manifest": self.manifest.to_json(),
            "summary": {
                "cases": len(self.cases),
                "passed": self.passed_cases,
                "pass_rate": self.passed_cases / len(self.cases) if self.cases else 0.0,
                "mean_score": self.mean_score,
            },
            "cases": [case.to_json() for case in self.cases],
        }

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> SuiteRun:
        return cls(
            manifest=Manifest.from_json(dict(payload["manifest"])),
            cases=[CaseResult.from_json(dict(item)) for item in payload["cases"]],
        )


def execute(
    root: Path,
    *,
    prompt_version: str,
    split: str = "eval",
    judge: bool = False,
    llm: LLM | None = None,
    created_at: str | None = None,
    git_sha: str | None = None,
    git_dirty: bool | None = None,
    capture_git: bool = True,
) -> SuiteRun:
    model = llm if llm is not None else build_llm(prompt_version)
    manifest = build_manifest(
        root,
        prompt_version=prompt_version,
        model=model.model,
        model_version=model.model_version,
        split=split,
        judge_enabled=judge,
        created_at=created_at,
        git_sha=git_sha,
        git_dirty=git_dirty,
        capture_git=capture_git,
    )
    cases: list[CaseResult] = []
    for incident in load_incidents(root, split):
        cases.append(_run_one(incident, model, split=split, judge=judge))
    return SuiteRun(manifest=manifest, cases=cases)


def _run_one(incident: Incident, llm: LLM, *, split: str, judge: bool) -> CaseResult:
    result = run_agent(incident, llm, split=split)
    checks = grade(incident.expected, result.output, result.tool_calls, result.error)
    judged = judge_case(
        llm,
        enabled=judge,
        incident_public=incident.public(),
        output=result.output,
    )
    return CaseResult(
        incident_id=incident.id,
        passed=all(check.passed for check in checks),
        checks=checks,
        output=result.output,
        error=result.error,
        judge=judged,
    )


def write_run(path: Path, run: SuiteRun) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run.to_json(), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def read_run(path: Path) -> SuiteRun:
    return SuiteRun.from_json(json.loads(path.read_text(encoding="utf-8")))
