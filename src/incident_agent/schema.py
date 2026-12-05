"""Triage decision schema. Validated without a third-party JSON Schema library."""

from __future__ import annotations

from typing import Any

from incident_agent.versions import SCHEMA_VERSION

SEVERITIES = ("sev1", "sev2", "sev3", "sev4")
REQUIRED_FIELDS = (
    "severity",
    "owning_team",
    "escalate",
    "key_facts",
    "actions",
    "summary",
)


def validate_decision(payload: Any) -> list[str]:
    """Return a list of schema problems. An empty list means the payload is valid."""
    problems: list[str] = []
    if not isinstance(payload, dict):
        return ["decision is not a JSON object"]
    extra = sorted(set(payload) - set(REQUIRED_FIELDS))
    if extra:
        problems.append("unexpected fields: " + ", ".join(extra))
    missing = [name for name in REQUIRED_FIELDS if name not in payload]
    if missing:
        problems.append("missing fields: " + ", ".join(missing))
        return problems
    severity = payload["severity"]
    if severity not in SEVERITIES:
        problems.append(f"severity must be one of {', '.join(SEVERITIES)}")
    team = payload["owning_team"]
    if not isinstance(team, str) or not team.strip():
        problems.append("owning_team must be a non-empty string")
    if not isinstance(payload["escalate"], bool):
        problems.append("escalate must be a boolean")
    problems.extend(_string_list("key_facts", payload["key_facts"]))
    problems.extend(_string_list("actions", payload["actions"]))
    summary = payload["summary"]
    if not isinstance(summary, str) or not summary.strip():
        problems.append("summary must be a non-empty string")
    return problems


def _string_list(name: str, value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        return [f"{name} must be a non-empty list of strings"]
    if any(not isinstance(item, str) or not item.strip() for item in value):
        return [f"{name} must contain only non-empty strings"]
    return []


def schema_document() -> dict[str, Any]:
    """A description of the decision object for prompts and reports."""
    return {
        "schema_version": SCHEMA_VERSION,
        "required": list(REQUIRED_FIELDS),
        "severity": list(SEVERITIES),
        "escalate": "boolean",
        "key_facts": "non-empty list of strings",
        "actions": "non-empty list of strings",
        "summary": "non-empty string",
        "additional_properties": False,
    }
