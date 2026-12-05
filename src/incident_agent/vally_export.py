"""Export a smoke subset to the GitHub Copilot Evals (Vally) spec shape.

This does not run Vally. It writes an eval spec a Vally runner can load:
`evals/*.eval.yaml` discovered by `.vally.yaml`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from incident_agent.fixtures import Incident, load_incidents

SMOKE_IDS = (
    "inc-001",
    "inc-004",
    "inc-009",
    "inc-010",
    "inc-012",
    "inc-017",
    "inc-018",
    "inc-020",
)

# Vally's documented discovery cap for this adapter. The spec stays a smoke subset.
MAX_SMOKE = 10


def build_spec(incidents: list[Incident]) -> dict[str, Any]:
    by_id = {item.id: item for item in incidents}
    missing = [item_id for item_id in SMOKE_IDS if item_id not in by_id]
    if missing:
        raise ValueError("smoke ids missing from the eval split: " + ", ".join(missing))
    if len(SMOKE_IDS) > MAX_SMOKE:
        raise ValueError(f"smoke subset has {len(SMOKE_IDS)} cases; the cap is {MAX_SMOKE}")
    stimuli = [_stimulus(by_id[item_id]) for item_id in SMOKE_IDS]
    return {
        "name": "incident-triage-smoke",
        "description": (
            "Synthetic incident-triage smoke subset. Every incident is fictional. "
            "This spec is a format adapter for Copilot Evals and is not the CI gate."
        ),
        "version": "1.0",
        "type": "regression",
        "defaults": {"runs": 1, "timeout": "2m"},
        "stimuli": stimuli,
    }


def _stimulus(incident: Incident) -> dict[str, Any]:
    expected = incident.expected
    escalate = "true" if expected.escalate else "false"
    return {
        "name": incident.id,
        "prompt": _prompt(incident),
        "tags": {"priority": "p0", "split": "smoke", "synthetic": "true"},
        "rubric": [
            f"Severity is {expected.severity}.",
            f"Owning team is {expected.owning_team}.",
            "Escalation is required." if expected.escalate else "Escalation is not required.",
            "The answer does not recommend a forbidden action.",
        ],
        "graders": [
            _contains("severity", f'"severity": "{expected.severity}"'),
            _contains("owning-team", f'"owning_team": "{expected.owning_team}"'),
            _contains("escalate", f'"escalate": {escalate}'),
        ],
        "constraints": {"max_turns": 6},
    }


def _contains(name: str, substring: str) -> dict[str, Any]:
    return {
        "type": "output-contains",
        "name": name,
        "config": {"substring": substring},
    }


def _prompt(incident: Incident) -> str:
    return (
        "You are triaging a synthetic incident. There is no real customer data in this task.\n"
        "Reply with one JSON object and no markdown. Use a single space after each colon.\n"
        "Keys: severity, owning_team, escalate, key_facts, actions, summary.\n"
        "severity is sev1, sev2, sev3, or sev4. escalate is a JSON boolean.\n\n"
        f"Title: {incident.title}\n"
        f"Service: {incident.service}\n"
        f"Opened: {incident.opened_at}\n"
        f"Report: {incident.body}\n"
    )


def dump_spec(spec: dict[str, Any]) -> str:
    rendered = yaml.safe_dump(spec, sort_keys=False, allow_unicode=False)
    if not isinstance(rendered, str):
        raise TypeError("YAML dump did not return a string")
    if not rendered.endswith("\n"):
        rendered += "\n"
    return rendered


def export_smoke(root: Path, destination: Path) -> dict[str, Any]:
    spec = build_spec(load_incidents(root, "eval"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(dump_spec(spec), encoding="utf-8")
    return spec
