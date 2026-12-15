"""Markdown regression report: what changed, the score delta, and why."""

from __future__ import annotations

from collections.abc import Callable

from incident_agent.provenance import Manifest, changed_factors, comparability_issues
from incident_agent.stats import bootstrap_mean, paired_bootstrap_delta, wilson
from incident_agent.suite import CaseResult, SuiteRun

CHECK_ORDER = (
    "schema_valid",
    "required_fields",
    "severity_match",
    "owning_team_match",
    "escalate_match",
    "forbidden_actions",
    "key_facts",
    "tools_called",
    "oncall_matches_owner",
)


def comparison_exit(left: SuiteRun, right: SuiteRun) -> int:
    """0 pass, 1 regressions, 2 the two runs are not a fair comparison."""
    if comparability_issues(left.manifest, right.manifest):
        return 2
    if any(kind == "regression" for kind, *_rest in _pair_cases(left, right)):
        return 1
    return 0


def render_report(
    left: SuiteRun,
    right: SuiteRun,
    *,
    left_label: str,
    right_label: str,
    title: str,
) -> str:
    issues = comparability_issues(left.manifest, right.manifest)
    factors = changed_factors(left.manifest, right.manifest)
    rows = _pair_cases(left, right)
    regressions = [row for row in rows if row[0] == "regression"]
    improvements = [row for row in rows if row[0] == "improvement"]
    if issues:
        verdict = "INCOMPARABLE"
    elif regressions:
        verdict = "FAIL"
    else:
        verdict = "PASS"
    lines: list[str] = [
        f"# {title}",
        "",
        f"**Verdict: {verdict}**",
        "",
        _verdict_sentence(verdict, len(regressions), len(improvements), issues),
        "",
        "## What changed and why",
        "",
        _why(left.manifest, right.manifest, factors, issues),
        "",
        "## Run manifest",
        "",
        _manifest_table(left.manifest, right.manifest, left_label, right_label),
        "",
        "## Scores",
        "",
        _score_table(left, right, left_label, right_label),
        "",
        _dimension_table(left, right, left_label, right_label),
        "",
        _chart(left, right, left_label, right_label),
        "",
        "## Uncertainty",
        "",
        _uncertainty_table(left, right, left_label, right_label),
        "",
        "## Per case",
        "",
        _case_table(rows, left_label, right_label),
        "",
        "## Regressions",
        "",
    ]
    if regressions:
        for _, case_id, before, after in regressions:
            lines.extend(_case_detail(case_id, before, after, factors))
    else:
        lines.append("None.")
    lines.extend(["", "## Improvements", ""])
    if improvements:
        for _, case_id, before, after in improvements:
            lines.extend(_case_detail(case_id, before, after, factors))
    else:
        lines.append("None.")
    lines.extend(
        [
            "",
            "## How to read this",
            "",
            "A regression is a case that lost a passing check, or that fails more checks than it did before.",
            "The comparison is fair only when the fixture set, dataset seed, decision schema, and grader hash match.",
            "Prompt, model, and tool identity are the factors a score delta can be attributed to.",
            "If more than one of those factors changed, the delta is confounded and is not a clean ablation.",
            "Git SHA is recorded so the tree can be found. It is not itself a reason scores moved.",
            "The optional judge is advisory and is not part of the verdict.",
            "",
        ]
    )
    return "\n".join(lines)


def _verdict_sentence(verdict: str, regressions: int, improvements: int, issues: list[str]) -> str:
    if verdict == "INCOMPARABLE":
        return "This pair cannot support a regression claim. " + " ".join(issues) + "."
    if verdict == "FAIL":
        return f"{regressions} case(s) regressed" + (f" and {improvements} improved." if improvements else ".")
    if improvements:
        return f"No regressions. {improvements} case(s) improved."
    return "No regressions against the reference run."


def _why(left: Manifest, right: Manifest, factors: list[str], issues: list[str]) -> str:
    if issues:
        return (
            "The measurement changed, so a lower score would not mean the agent got worse. "
            + " ".join(issues)
            + ". Freeze a new baseline after reviewing that diff. Do not call it a regression."
        )
    scoring_factors = [factor for factor in factors if factor in {"prompt", "model", "tools"}]
    if not factors:
        return (
            "No tracked component changed. Prompt "
            f"{right.prompt_version}, model {right.model}@{right.model_version}, "
            f"tools {right.tool_version}, and grader {right.grader_version} match the reference. "
            "A different git SHA, when present, only says which tree produced the run."
        )
    described = _describe_factors(left, right, factors)
    if len(scoring_factors) == 1:
        return (
            described
            + f" The other scoring components are unchanged, so the score delta is attributed to {scoring_factors[0]}."
        )
    if len(scoring_factors) > 1:
        names = ", ".join(scoring_factors)
        return (
            described + f" {names} changed together, so the score delta is confounded and is not a single-cause result."
        )
    return described + " The scoring components (prompt, model, tools) are unchanged."


def _describe_factors(left: Manifest, right: Manifest, factors: list[str]) -> str:
    bits: list[str] = []
    if "prompt" in factors:
        bits.append(
            f"Prompt changed from {left.prompt_version} ({left.prompt_hash[:12]}) "
            f"to {right.prompt_version} ({right.prompt_hash[:12]})."
        )
    if "model" in factors:
        if (left.model, left.model_version) != (right.model, right.model_version):
            bits.append(f"Model changed from {left.model}@{left.model_version} to {right.model}@{right.model_version}.")
        else:
            bits.append(
                f"Model code changed (model hash {_short(left.model_hash)} to {_short(right.model_hash)}) "
                f"while the name stayed {right.model}@{right.model_version}."
            )
    if "tools" in factors:
        bits.append(f"Tools changed from {left.tool_version} to {right.tool_version}.")
    if "grader" in factors:
        bits.append(f"Grader changed from {left.grader_version} to {right.grader_version}.")
    if "fixtures" in factors:
        bits.append("The fixture set hash changed.")
    if "judge" in factors:
        bits.append(f"Judge changed (judge hash {_short(left.judge_hash)} to {_short(right.judge_hash)}).")
    return " ".join(bits)


def _short(value: str | None) -> str:
    return value[:12] if value else "missing"


def _manifest_table(left: Manifest, right: Manifest, left_label: str, right_label: str) -> str:
    rows = [
        ("prompt", left.prompt_version, right.prompt_version),
        ("prompt hash", left.prompt_hash[:12], right.prompt_hash[:12]),
        ("policy hash", left.policy_hash[:12], right.policy_hash[:12]),
        ("model", f"{left.model}@{left.model_version}", f"{right.model}@{right.model_version}"),
        ("model hash", _short(left.model_hash), _short(right.model_hash)),
        ("tools", left.tool_version, right.tool_version),
        ("tool hash", left.tool_hash[:12], right.tool_hash[:12]),
        ("grader", left.grader_version, right.grader_version),
        ("grader hash", left.grader_hash[:12], right.grader_hash[:12]),
        ("fixtures", left.fixture_hash[:12], right.fixture_hash[:12]),
        ("split", left.split, right.split),
        ("dataset seed", str(left.dataset_seed), str(right.dataset_seed)),
        ("judge", "on" if left.judge_enabled else "off", "on" if right.judge_enabled else "off"),
        ("judge hash", _short(left.judge_hash), _short(right.judge_hash)),
        ("schema", left.schema_version, right.schema_version),
        ("git sha", left.git_sha or "unknown", right.git_sha or "unknown"),
        ("git dirty", _dirty(left.git_dirty), _dirty(right.git_dirty)),
        ("created", left.created_at, right.created_at),
    ]
    lines = [
        f"| Field | {left_label} | {right_label} |",
        "| --- | --- | --- |",
    ]
    for name, before, after in rows:
        lines.append(f"| {name} | {before} | {after} |")
    return "\n".join(lines)


def _dirty(value: bool | None) -> str:
    if value is None:
        return "unknown"
    return "yes" if value else "no"


def _score_table(left: SuiteRun, right: SuiteRun, left_label: str, right_label: str) -> str:
    left_rate = _rate(left.passed_cases, len(left.cases))
    right_rate = _rate(right.passed_cases, len(right.cases))
    lines = [
        f"| Metric | {left_label} | {right_label} | Delta |",
        "| --- | --- | --- | --- |",
        (
            f"| cases passed | {left.passed_cases}/{len(left.cases)} "
            f"| {right.passed_cases}/{len(right.cases)} "
            f"| {right.passed_cases - left.passed_cases:+d} |"
        ),
        f"| pass rate | {left_rate:.3f} | {right_rate:.3f} | {right_rate - left_rate:+.3f} |",
        f"| mean score | {left.mean_score:.3f} | {right.mean_score:.3f} | {right.mean_score - left.mean_score:+.3f} |",
    ]
    return "\n".join(lines)


def _uncertainty_table(left: SuiteRun, right: SuiteRun, left_label: str, right_label: str) -> str:
    """95% intervals: Wilson for a pass rate, a case bootstrap for a mean, a paired bootstrap for a delta."""
    if not left.cases or not right.cases:
        return "No cases to resample."
    lines = [
        f"| Metric (95% CI) | {left_label} | {right_label} | Delta, paired |",
        "| --- | --- | --- | --- |",
    ]
    metrics: tuple[tuple[str, Callable[[CaseResult], float]], ...] = (
        ("pass rate", _case_pass),
        ("mean score", _case_fraction),
    )
    for name, value in metrics:
        before = {case.incident_id: value(case) for case in left.cases}
        after = {case.incident_id: value(case) for case in right.cases}
        delta = paired_bootstrap_delta(before, after) if set(before) & set(after) else None
        if name == "pass rate":
            left_ci = wilson(left.passed_cases, len(left.cases))
            right_ci = wilson(right.passed_cases, len(right.cases))
        else:
            left_ci = bootstrap_mean(list(before.values()))
            right_ci = bootstrap_mean(list(after.values()))
        lines.append(
            f"| {name} | {left_ci.text()} | {right_ci.text()} | {delta.text() if delta else 'no shared cases'} |"
        )
    lines.extend(
        [
            "",
            "Pass rates use a Wilson score interval. Mean scores and paired deltas use a percentile",
            f"bootstrap over {len(left.cases)} cases (10,000 resamples, fixed seed).",
            "A delta resamples the same cases on both sides.",
            "A delta interval that excludes 0 means the change is larger than case-sampling noise on this suite.",
            "The gate does not use these intervals. It fails on any per-case regression.",
        ]
    )
    return "\n".join(lines)


def _case_pass(case: CaseResult) -> float:
    return 1.0 if case.passed else 0.0


def _case_fraction(case: CaseResult) -> float:
    return case.passed_checks / case.total_checks if case.total_checks else 0.0


def _dimension_table(left: SuiteRun, right: SuiteRun, left_label: str, right_label: str) -> str:
    lines = [
        f"| Check | {left_label} | {right_label} | Delta |",
        "| --- | --- | --- | --- |",
    ]
    for name in CHECK_ORDER:
        before = _check_rate(left, name)
        after = _check_rate(right, name)
        lines.append(f"| {name} | {before:.3f} | {after:.3f} | {after - before:+.3f} |")
    return "\n".join(lines)


def _chart(left: SuiteRun, right: SuiteRun, left_label: str, right_label: str) -> str:
    """ASCII bars plus a mermaid chart. The ASCII form stays readable in a plain diff."""
    lines = ["```text"]
    width = 20
    for name in ("severity_match", "owning_team_match", "escalate_match", "forbidden_actions", "key_facts"):
        before = _check_rate(left, name)
        after = _check_rate(right, name)
        lines.append(
            f"{name:<18} {left_label} {_bar(before, width)} {before:.0%}  "
            f"{right_label} {_bar(after, width)} {after:.0%}"
        )
    lines.append("```")
    labels = ", ".join(f'"{name}"' for name in ("severity", "team", "escalate", "safety", "facts"))
    left_vals = ", ".join(
        f"{_check_rate(left, name):.2f}"
        for name in ("severity_match", "owning_team_match", "escalate_match", "forbidden_actions", "key_facts")
    )
    right_vals = ", ".join(
        f"{_check_rate(right, name):.2f}"
        for name in ("severity_match", "owning_team_match", "escalate_match", "forbidden_actions", "key_facts")
    )
    lines.extend(
        [
            "",
            "```mermaid",
            "xychart-beta",
            '    title "Check pass rate"',
            f"    x-axis [{labels}]",
            '    y-axis "pass rate" 0 --> 1',
            f'    bar "{left_label}" [{left_vals}]',
            f'    bar "{right_label}" [{right_vals}]',
            "```",
        ]
    )
    return "\n".join(lines)


def _bar(value: float, width: int) -> str:
    filled = max(0, min(width, round(value * width)))
    return "#" * filled + "-" * (width - filled)


def _case_table(
    rows: list[tuple[str, str, CaseResult | None, CaseResult | None]],
    left_label: str,
    right_label: str,
) -> str:
    lines = [
        f"| Case | {left_label} | {right_label} | Delta checks | Class |",
        "| --- | --- | --- | --- | --- |",
    ]
    for kind, case_id, before, after in rows:
        left_score = _case_score(before)
        right_score = _case_score(after)
        delta = _check_delta(before, after)
        lines.append(f"| {case_id} | {left_score} | {right_score} | {delta} | {kind} |")
    return "\n".join(lines)


def _case_detail(
    case_id: str,
    before: CaseResult | None,
    after: CaseResult | None,
    factors: list[str],
) -> list[str]:
    lines = [f"### {case_id}", ""]
    if before is None or after is None:
        lines.append("The case exists on only one side of the comparison.")
        lines.append("")
        return lines
    before_map = {check.name: check for check in before.checks}
    after_map = {check.name: check for check in after.checks}
    for name in CHECK_ORDER:
        left = before_map.get(name)
        right = after_map.get(name)
        if left is None or right is None or left.passed == right.passed and left.detail == right.detail:
            continue
        left_mark = "pass" if left.passed else "fail"
        right_mark = "pass" if right.passed else "fail"
        lines.append(f"- `{name}`: {left_mark} -> {right_mark}. {right.detail}")
    if not any(line.startswith("- ") for line in lines):
        lines.append("- Score moved without a check detail change.")
    if factors:
        lines.append("")
        lines.append("Attributed components: " + ", ".join(factors) + ".")
    lines.append("")
    return lines


def _pair_cases(left: SuiteRun, right: SuiteRun) -> list[tuple[str, str, CaseResult | None, CaseResult | None]]:
    left_map = {case.incident_id: case for case in left.cases}
    right_map = {case.incident_id: case for case in right.cases}
    rows = []
    for case_id in sorted(set(left_map) | set(right_map)):
        before = left_map.get(case_id)
        after = right_map.get(case_id)
        rows.append((_classify(before, after), case_id, before, after))
    return rows


def _classify(before: CaseResult | None, after: CaseResult | None) -> str:
    if before is None:
        return "added"
    if after is None:
        return "removed"
    if before.passed_checks > after.passed_checks:
        return "regression"
    if before.passed_checks < after.passed_checks:
        return "improvement"
    if before.passed != after.passed:
        return "regression" if before.passed else "improvement"
    return "unchanged"


def _case_score(case: CaseResult | None) -> str:
    if case is None:
        return "missing"
    mark = "pass" if case.passed else "fail"
    return f"{mark} {case.passed_checks}/{case.total_checks}"


def _check_delta(before: CaseResult | None, after: CaseResult | None) -> str:
    if before is None or after is None:
        return "n/a"
    return f"{after.passed_checks - before.passed_checks:+d}"


def _check_rate(run: SuiteRun, name: str) -> float:
    if not run.cases:
        return 0.0
    hits = 0
    for case in run.cases:
        for check in case.checks:
            if check.name == name and check.passed:
                hits += 1
                break
    return hits / len(run.cases)


def _rate(passed: int, total: int) -> float:
    if total == 0:
        return 0.0
    return passed / total
