"""Vally export, the CLI gate, and the GitHub Actions workflow."""

from __future__ import annotations

from pathlib import Path

import yaml

from incident_agent.cli import main
from incident_agent.fixtures import load_incidents
from incident_agent.vally_export import MAX_SMOKE, SMOKE_IDS, build_spec, dump_spec


def test_smoke_spec_is_a_small_vally_file(root: Path) -> None:
    spec = build_spec(load_incidents(root, "eval"))
    assert len(SMOKE_IDS) <= MAX_SMOKE
    assert len(spec["stimuli"]) == len(SMOKE_IDS)
    assert spec["name"] == "incident-triage-smoke"
    assert spec["type"] == "regression"
    for stimulus in spec["stimuli"]:
        assert stimulus["tags"]["synthetic"] == "true"
        kinds = [grader["type"] for grader in stimulus["graders"]]
        assert kinds == ["output-contains", "output-contains", "output-contains"]
        assert "expected" not in stimulus["prompt"]
    text = dump_spec(spec)
    loaded = yaml.safe_load(text)
    assert loaded["stimuli"][0]["name"] == SMOKE_IDS[0]


def test_committed_smoke_spec_matches_the_exporter(root: Path) -> None:
    path = root / "evals" / "incident-triage-smoke.eval.yaml"
    expected = dump_spec(build_spec(load_incidents(root, "eval")))
    assert path.read_text(encoding="utf-8") == expected


def test_vally_config_points_at_the_smoke_spec(root: Path) -> None:
    config = yaml.safe_load((root / ".vally.yaml").read_text(encoding="utf-8"))
    assert config["paths"]["evalFilenames"] == ["eval.yaml", "eval.yml", "*.eval.yaml"]
    assert config["suites"]["smoke"]["evals"] == ["evals/incident-triage-smoke.eval.yaml"]
    assert config["suites"]["smoke"]["filter"]["priority"] == "p0"


def test_cli_gate_passes_for_v2_and_the_v1_diff_is_written(root: Path, tmp_path: Path) -> None:
    report = tmp_path / "regression.md"
    code = main(
        [
            "--root",
            str(root),
            "run",
            "--prompt",
            "v2",
            "--baseline",
            str(root / "baselines" / "main.json"),
            "--report",
            str(report),
        ]
    )
    assert code == 0
    text = report.read_text(encoding="utf-8")
    assert "Verdict: PASS" in text
    diff = tmp_path / "v1-vs-v2.md"
    compare = main(
        [
            "--root",
            str(root),
            "compare",
            "--left",
            "v1",
            "--right",
            "v2",
            "--report",
            str(diff),
        ]
    )
    assert compare == 0
    body = diff.read_text(encoding="utf-8")
    assert "attributed to prompt" in body
    assert "inc-001" in body


def test_workflow_runs_the_mock_suite_and_publishes_the_report(root: Path) -> None:
    workflow = yaml.safe_load((root / ".github/workflows/eval.yml").read_text(encoding="utf-8"))
    assert "pull_request" in workflow["on"]
    job = workflow["jobs"]["regression"]
    scripts = [step.get("run", "") for step in job["steps"]]
    assert "make test" in scripts
    assert "make eval" in scripts
    upload = next(step for step in job["steps"] if step.get("uses", "").startswith("actions/upload-artifact"))
    assert upload["if"].startswith("always()")
    assert "reports/regression.md" in upload["with"]["path"]
    comment = next(step for step in job["steps"] if "github-script" in step.get("uses", ""))
    assert "pull_request" in comment["if"]
    assert "reports/v1-vs-v2.md" in comment["with"]["script"]


def test_ci_runs_the_oldest_python_that_pyproject_accepts(root: Path) -> None:
    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    oldest = pyproject.split('requires-python = ">=', 1)[1].split('"', 1)[0]
    workflow = yaml.safe_load((root / ".github/workflows/eval.yml").read_text(encoding="utf-8"))
    versions = workflow["jobs"]["regression"]["strategy"]["matrix"]["python-version"]
    assert oldest in versions
    assert f'python_version = "{oldest}"' in pyproject
