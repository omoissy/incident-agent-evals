"""Command line for the offline suite, the v1/v2 diff, and the Vally export."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from incident_agent.llm import ProviderError, judge_enabled_from_env
from incident_agent.provenance import comparability_issues
from incident_agent.reliability import measure, render
from incident_agent.report import comparison_exit, render_report
from incident_agent.suite import SuiteRun, execute, read_run, write_run
from incident_agent.vally_export import export_smoke
from incident_agent.versions import MOCK_MODEL


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="incident-eval")
    parser.add_argument("--root", type=Path, default=None, help="repository root (default: cwd)")
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="run one prompt and optionally gate it against a baseline")
    _add_common(run_parser)
    run_parser.add_argument("--baseline", type=Path, default=None)
    run_parser.add_argument("--report", type=Path, default=None)
    run_parser.add_argument("--judge", action="store_true", help="enable the advisory judge")
    run_parser.set_defaults(func=_cmd_run)

    compare_parser = sub.add_parser("compare", help="run two prompts and write a diff report")
    _add_common(compare_parser)
    compare_parser.add_argument("--left", required=True, choices=("v1", "v2"))
    compare_parser.add_argument("--right", required=True, choices=("v1", "v2"))
    compare_parser.add_argument("--report", type=Path, required=True)
    compare_parser.set_defaults(func=_cmd_compare)

    freeze_parser = sub.add_parser("freeze", help="write a mock baseline for the current tree")
    _add_common(freeze_parser)
    freeze_parser.add_argument("--out", type=Path, required=True)
    freeze_parser.set_defaults(func=_cmd_freeze)

    reliability_parser = sub.add_parser("reliability", help="repeat one prompt and report pass^k per case")
    _add_common(reliability_parser)
    reliability_parser.add_argument("--trials", type=int, default=5)
    reliability_parser.add_argument("--report", type=Path, default=None)
    reliability_parser.set_defaults(func=_cmd_reliability)

    export_parser = sub.add_parser("export-vally", help="write the Copilot Evals smoke spec")
    export_parser.add_argument("--out", type=Path, required=True)
    export_parser.set_defaults(func=_cmd_export)

    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ProviderError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--prompt", choices=("v1", "v2"), default="v2")
    parser.add_argument("--split", choices=("eval", "dev"), default="eval")


def _root(args: argparse.Namespace) -> Path:
    return Path(args.root).resolve() if args.root else Path.cwd()


def _judge(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "judge", False) or judge_enabled_from_env())


def _cmd_run(args: argparse.Namespace) -> int:
    root = _root(args)
    current = execute(root, prompt_version=args.prompt, split=args.split, judge=_judge(args))
    print(f"{current.passed_cases}/{len(current.cases)} passed (prompt {args.prompt}, model {current.manifest.model})")
    if args.baseline is None:
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(_solo_report(current), encoding="utf-8")
        return 0 if current.passed_cases == len(current.cases) else 1
    reference = read_run(args.baseline)
    if args.report:
        text = render_report(
            reference,
            current,
            left_label="baseline",
            right_label="current",
            title="Incident agent regression report",
        )
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
        print(f"wrote {args.report}")
    code = comparison_exit(reference, current)
    if code == 2:
        print("incomparable with baseline: " + "; ".join(comparability_issues(reference.manifest, current.manifest)))
    elif code == 1:
        print("regressions against baseline")
    return code


def _cmd_compare(args: argparse.Namespace) -> int:
    root = _root(args)
    if args.split != "eval":
        print("compare the eval split; the dev split is not a scored set", file=sys.stderr)
        return 2
    left = execute(root, prompt_version=args.left, split=args.split, judge=False)
    right = execute(root, prompt_version=args.right, split=args.split, judge=False)
    text = render_report(
        left,
        right,
        left_label=args.left,
        right_label=args.right,
        title=f"Incident agent diff {args.left} vs {args.right}",
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(text, encoding="utf-8")
    print(f"wrote {args.report}")
    # Diagnostic report. The baseline gate, not this diff, fails CI.
    return 0


def _cmd_freeze(args: argparse.Namespace) -> int:
    root = _root(args)
    run = execute(root, prompt_version=args.prompt, split=args.split, judge=False)
    if run.manifest.model != MOCK_MODEL:
        print("freeze the mock provider only; a live model is not a stable baseline", file=sys.stderr)
        return 2
    if run.manifest.git_dirty is not False:
        state = "has uncommitted changes" if run.manifest.git_dirty else "is not a git checkout"
        print(
            f"refusing to freeze: the working tree {state}, so the baseline could not name the code it came from",
            file=sys.stderr,
        )
        return 2
    failed = [case.incident_id for case in run.cases if not case.passed]
    if failed:
        print("refusing to freeze a failing suite: " + ", ".join(failed), file=sys.stderr)
        return 1
    write_run(args.out, run)
    print(f"wrote {args.out}")
    return 0


def _cmd_reliability(args: argparse.Namespace) -> int:
    if args.trials < 1:
        print("--trials must be at least 1", file=sys.stderr)
        return 2
    root = _root(args)
    runs = [
        execute(root, prompt_version=args.prompt, split=args.split, judge=False, capture_git=False)
        for _ in range(args.trials)
    ]
    result = measure(runs)
    model = f"{runs[0].manifest.model}@{runs[0].manifest.model_version}"
    print(f"{args.trials} trial(s), prompt {args.prompt}, model {model}")
    for k, value in result.curve.items():
        print(f"pass^{k}={value:.3f}")
    print("flaky: " + (", ".join(result.flaky) or "none"))
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(render(result, prompt=args.prompt, model=model), encoding="utf-8")
        print(f"wrote {args.report}")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    root = _root(args)
    spec = export_smoke(root, args.out)
    print(f"wrote {args.out} ({len(spec['stimuli'])} stimuli)")
    return 0


def _solo_report(run: SuiteRun) -> str:
    lines = [
        "# Incident agent run",
        "",
        f"Prompt {run.manifest.prompt_version}, model {run.manifest.model}@{run.manifest.model_version}.",
        f"Passed {run.passed_cases}/{len(run.cases)}. Mean score {run.mean_score:.3f}.",
        "",
        "No baseline was supplied, so this file is a score dump, not a regression verdict.",
        "",
    ]
    for case in run.cases:
        mark = "pass" if case.passed else "fail"
        lines.append(f"- {case.incident_id}: {mark} {case.passed_checks}/{case.total_checks}")
    lines.append("")
    return "\n".join(lines)
