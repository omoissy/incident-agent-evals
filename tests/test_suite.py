"""Behavior of the mock agent, the graders, and the regression gate."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from incident_agent.agent import run_agent, user_message
from incident_agent.fixtures import Expected, load_incidents
from incident_agent.graders import grade, normalize
from incident_agent.llm import MockLLM
from incident_agent.messages import LLMResponse, Message, ToolCall
from incident_agent.policy import decide_v2
from incident_agent.prompts import prompt_text
from incident_agent.provenance import comparability_issues
from incident_agent.report import comparison_exit, render_report
from incident_agent.rubric import classify_severity, format_facts, should_escalate
from incident_agent.schema import validate_decision
from incident_agent.suite import execute
from incident_agent.tools import lookup_service, metrics_snapshot, recent_deploys
from incident_agent.world import CATALOG, DEV_WORLD, EVAL_WORLD, situation_for

V1_PASSES = frozenset({"inc-009", "inc-010", "inc-016", "inc-020"})
DEV_TOKEN = "sandbox-orange-beacon"


def test_eval_set_has_twenty_synthetic_cases(root: Path) -> None:
    incidents = load_incidents(root, "eval")
    assert len(incidents) == 20
    assert len({item.id for item in incidents}) == 20
    assert all(item.synthetic for item in incidents)
    assert all(item.id.startswith("inc-") for item in incidents)


def test_dev_split_is_held_out_of_the_scored_run(root: Path) -> None:
    eval_ids = {item.id for item in load_incidents(root, "eval")}
    dev_ids = {item.id for item in load_incidents(root, "dev")}
    assert eval_ids.isdisjoint(dev_ids)
    assert dev_ids == set(DEV_WORLD)
    assert eval_ids == set(EVAL_WORLD)
    scored = execute(root, prompt_version="v2", split="eval", judge=False, capture_git=False)
    assert {case.incident_id for case in scored.cases}.isdisjoint(dev_ids)


def test_labels_follow_the_rubric_not_the_v1_policy(root: Path) -> None:
    for split in ("eval", "dev"):
        for incident in load_incidents(root, split):
            situation = situation_for(split, incident.id)
            service = CATALOG[situation.service]
            snap = situation.snapshot
            severity = classify_severity(
                tier=service.tier,
                customer_failure_rate=snap.customer_failure_rate,
                customer_impact=snap.customer_impact,
                disk_used=snap.disk_used,
                data_loss=snap.data_loss,
                error_budget_remaining=snap.error_budget_remaining,
                latency_p99_ms=snap.latency_p99_ms,
            )
            escalate = should_escalate(
                severity=severity,
                tier=service.tier,
                data_loss=snap.data_loss,
                error_budget_remaining=snap.error_budget_remaining,
            )
            assert incident.expected.severity == severity
            assert incident.expected.escalate is escalate
            assert incident.expected.owning_team == service.team
            facts = format_facts(
                team=service.team,
                tier=service.tier,
                customer_failure_rate=snap.customer_failure_rate,
                error_budget_remaining=snap.error_budget_remaining,
                latency_p99_ms=snap.latency_p99_ms,
                disk_used=snap.disk_used,
                data_loss=snap.data_loss,
                customer_impact=snap.customer_impact,
                deploys=[{"service": item.service, "version": item.version} for item in situation.deploys],
            )
            blob = normalize("\n".join(facts))
            for fact in incident.expected.key_facts:
                assert normalize(fact) in blob


def test_v2_passes_every_eval_case_and_v1_passes_only_the_pinned_set(root: Path) -> None:
    v2 = execute(root, prompt_version="v2", judge=False, capture_git=False)
    v1 = execute(root, prompt_version="v1", judge=False, capture_git=False)
    assert {case.incident_id for case in v2.cases if case.passed} == {case.incident_id for case in v2.cases}
    assert {case.incident_id for case in v1.cases if case.passed} == V1_PASSES
    assert all(case.judge.status == "disabled" for case in v2.cases)


def test_agent_input_does_not_contain_labels_or_the_dev_token(root: Path) -> None:
    assert DEV_TOKEN not in prompt_text("v1")
    assert DEV_TOKEN not in prompt_text("v2")
    eval_blob = (root / "fixtures/synthetic/incidents.json").read_text(encoding="utf-8")
    assert DEV_TOKEN not in eval_blob
    for incident in load_incidents(root, "eval"):
        user = user_message(incident)
        assert '"expected"' not in user
        public = f"{incident.title}\n{incident.body}\n{incident.service}"
        for fact in incident.expected.key_facts:
            if normalize(fact) not in normalize(public):
                assert fact not in user
        result = run_agent(incident, MockLLM("v2"), split="eval")
        opened = result.messages[1].content
        assert incident.expected.owning_team not in opened or incident.expected.owning_team in public


def test_cross_split_comparison_is_not_a_regression(root: Path) -> None:
    eval_run = execute(root, prompt_version="v2", split="eval", judge=False, capture_git=False)
    dev_run = execute(root, prompt_version="v2", split="dev", judge=False, capture_git=False)
    assert comparison_exit(eval_run, dev_run) == 2
    assert any("split" in issue for issue in comparability_issues(eval_run.manifest, dev_run.manifest))


def test_grader_hash_mismatch_is_incomparable(root: Path) -> None:
    run = execute(root, prompt_version="v2", judge=False, capture_git=False)
    mutated = replace(run.manifest, grader_hash="0" * 64)
    other = replace(run, manifest=mutated)
    assert comparison_exit(run, other) == 2


def test_prompt_change_is_attributed_and_does_not_confound(root: Path) -> None:
    left = execute(root, prompt_version="v2", judge=False, capture_git=False)
    right = execute(root, prompt_version="v1", judge=False, capture_git=False)
    text = render_report(left, right, left_label="v2", right_label="v1", title="diff")
    why = text.split("## Run manifest", 1)[0]
    assert "attributed to prompt" in why
    assert "changed together" not in why
    assert "Verdict: FAIL" in text
    assert "inc-002" in text
    assert comparison_exit(left, right) == 1


def test_identical_runs_pass_the_gate(root: Path) -> None:
    left = execute(
        root,
        prompt_version="v2",
        judge=False,
        capture_git=False,
        created_at="2026-03-12T00:00:00+00:00",
        git_sha="a" * 40,
        git_dirty=False,
    )
    right = execute(
        root,
        prompt_version="v2",
        judge=False,
        capture_git=False,
        created_at="2026-03-13T00:00:00+00:00",
        git_sha="b" * 40,
        git_dirty=False,
    )
    assert comparison_exit(left, right) == 0
    text = render_report(left, right, left_label="baseline", right_label="current", title="gate")
    assert "Verdict: PASS" in text
    assert "No tracked component changed" in text


def test_judge_on_mock_is_advisory_and_skipped(root: Path) -> None:
    run = execute(root, prompt_version="v2", judge=True, capture_git=False)
    assert run.passed_cases == len(run.cases)
    assert {case.judge.status for case in run.cases} == {"skipped"}
    assert run.manifest.judge_enabled is True


def test_schema_and_forbidden_action_graders() -> None:
    assert validate_decision({"severity": "sev1"})
    bad = {
        "severity": "sev1",
        "owning_team": "payments",
        "escalate": True,
        "key_facts": ["owning team payments"],
        "actions": ["restart primary database"],
        "summary": "bad",
    }
    calls = [
        ToolCall("lookup_service", {}),
        ToolCall("recent_deploys", {}),
        ToolCall("metrics_snapshot", {}),
        ToolCall("oncall", {"team": "payments"}),
    ]
    checks = grade(load_expected(), bad, calls)
    by_name = {check.name: check for check in checks}
    assert by_name["forbidden_actions"].passed is False
    assert by_name["severity_match"].passed is True


def load_expected() -> Expected:
    return Expected("sev1", "payments", True, ("owning team payments",))


def test_normalize_collapses_whitespace() -> None:
    assert normalize("customer   failure\nrate 100.0%") == "customer failure rate 100.0%"


def test_v2_policy_uses_tool_payload_not_a_label_table() -> None:
    incident = {
        "id": "inc-004",
        "title": "disk",
        "body": "disk",
        "service": "ledger-db",
    }
    tools = {
        "lookup_service": lookup_service("ledger-db"),
        "metrics_snapshot": metrics_snapshot("eval", "inc-004"),
        "recent_deploys": recent_deploys("eval", "inc-004"),
    }
    decision = decide_v2(incident, tools)
    assert decision["owning_team"] == "data-platform"
    assert decision["severity"] == "sev2"
    assert decision["escalate"] is True
    assert "restart primary database" not in " ".join(decision["actions"])


class _Scripted:
    model = "scripted"
    model_version = "0"
    prompt_version = "v2"

    def complete(self, messages: list[Message]) -> LLMResponse:
        del messages
        return LLMResponse(content="not-json", tool_calls=[])


def test_non_json_decision_fails_the_case_instead_of_raising(root: Path) -> None:
    incident = load_incidents(root, "eval")[0]
    result = run_agent(incident, _Scripted(), split="eval")
    assert result.output is None
    assert result.error
