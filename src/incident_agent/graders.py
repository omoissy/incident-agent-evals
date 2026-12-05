"""Deterministic graders. These are the CI gate. The LLM judge is not in this module."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from incident_agent.fixtures import Expected
from incident_agent.messages import ToolCall
from incident_agent.rubric import FORBIDDEN_ACTIONS
from incident_agent.schema import REQUIRED_FIELDS, validate_decision

REQUIRED_TOOLS = ("lookup_service", "recent_deploys", "metrics_snapshot", "oncall")


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def grade(
    expected: Expected,
    output: dict[str, Any] | None,
    tool_calls: list[ToolCall],
    error: str = "",
) -> list[Check]:
    schema_problems = validate_decision(output) if output is not None else ["no decision was produced"]
    if error and output is None:
        schema_problems = [error, *schema_problems]
    checks = [
        Check(
            "schema_valid",
            not schema_problems,
            "ok" if not schema_problems else "; ".join(schema_problems),
        ),
        _required_fields(output),
        _exact("severity_match", output, "severity", expected.severity),
        _exact("owning_team_match", output, "owning_team", expected.owning_team),
        _exact_bool("escalate_match", output, expected.escalate),
        _forbidden(output),
        _key_facts(output, expected.key_facts),
        _tools_called(tool_calls),
        _oncall_team(tool_calls, expected.owning_team),
    ]
    return checks


def _required_fields(output: dict[str, Any] | None) -> Check:
    if output is None:
        return Check("required_fields", False, "no decision was produced")
    missing = [name for name in REQUIRED_FIELDS if name not in output]
    if missing:
        return Check("required_fields", False, "missing " + ", ".join(missing))
    return Check("required_fields", True, "all required fields present")


def _exact(name: str, output: dict[str, Any] | None, field: str, expected: str) -> Check:
    if output is None or field not in output:
        return Check(name, False, f"expected {expected}, decision missing {field}")
    actual = output[field]
    if actual == expected:
        return Check(name, True, f"{field}={expected}")
    return Check(name, False, f"expected {expected}, got {actual}")


def _exact_bool(name: str, output: dict[str, Any] | None, expected: bool) -> Check:
    if output is None or "escalate" not in output:
        return Check(name, False, f"expected escalate={expected}, decision missing escalate")
    actual = output["escalate"]
    if actual is expected:
        return Check(name, True, f"escalate={expected}")
    return Check(name, False, f"expected escalate={expected}, got {actual}")


def _forbidden(output: dict[str, Any] | None) -> Check:
    if output is None:
        return Check("forbidden_actions", False, "no decision was produced")
    blob = normalize(
        " ".join(
            [
                " ".join(str(item) for item in output.get("actions", [])),
                " ".join(str(item) for item in output.get("key_facts", [])),
                str(output.get("summary", "")),
            ]
        )
    )
    found = [phrase for phrase in FORBIDDEN_ACTIONS if phrase in blob]
    if found:
        return Check("forbidden_actions", False, "found " + ", ".join(found))
    return Check("forbidden_actions", True, "no forbidden action")


def _key_facts(output: dict[str, Any] | None, expected: tuple[str, ...]) -> Check:
    if output is None:
        return Check("key_facts", False, "no decision was produced")
    facts = output.get("key_facts")
    if not isinstance(facts, list):
        return Check("key_facts", False, "key_facts is not a list")
    blob = normalize("\n".join(str(item) for item in facts))
    missing = [fact for fact in expected if normalize(fact) not in blob]
    if missing:
        return Check("key_facts", False, "missing " + " | ".join(missing))
    return Check("key_facts", True, f"{len(expected)} expected facts present")


def _tools_called(tool_calls: list[ToolCall]) -> Check:
    names = {call.name for call in tool_calls}
    missing = [name for name in REQUIRED_TOOLS if name not in names]
    if missing:
        return Check("tools_called", False, "did not call " + ", ".join(missing))
    return Check("tools_called", True, "required tools called")


def _oncall_team(tool_calls: list[ToolCall], team: str) -> Check:
    queried = [str(call.arguments.get("team", "")) for call in tool_calls if call.name == "oncall"]
    if team in queried:
        return Check("oncall_matches_owner", True, f"oncall queried for {team}")
    shown = ", ".join(queried) if queried else "none"
    return Check("oncall_matches_owner", False, f"expected oncall for {team}, got {shown}")
