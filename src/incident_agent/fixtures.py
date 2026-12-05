"""Load synthetic incident fixtures. Expected labels stay on the Incident object."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from incident_agent.schema import SEVERITIES
from incident_agent.versions import DATASET_NAME, DATASET_SEED
from incident_agent.world import CATALOG

SPLIT_FILES = {
    "eval": Path("fixtures/synthetic/incidents.json"),
    "dev": Path("fixtures/dev/incidents.json"),
}


@dataclass(frozen=True)
class Expected:
    severity: str
    owning_team: str
    escalate: bool
    key_facts: tuple[str, ...]


@dataclass(frozen=True)
class Incident:
    id: str
    title: str
    body: str
    service: str
    opened_at: str
    synthetic: bool
    split: str
    expected: Expected

    def public(self) -> dict[str, Any]:
        """Fields the agent is allowed to see. Labels are not included."""
        return {
            "id": self.id,
            "synthetic": self.synthetic,
            "title": self.title,
            "body": self.body,
            "service": self.service,
            "opened_at": self.opened_at,
        }


def fixture_path(root: Path, split: str) -> Path:
    try:
        relative = SPLIT_FILES[split]
    except KeyError as exc:
        raise ValueError(f"unknown split {split}") from exc
    return root / relative


def load_incidents(root: Path, split: str) -> list[Incident]:
    path = fixture_path(root, split)
    payload = json.loads(path.read_text(encoding="utf-8"))
    _check_dataset(payload, split)
    incidents = [_parse_incident(row, split) for row in payload["incidents"]]
    ids = [item.id for item in incidents]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate incident ids in {path}")
    return incidents


def _check_dataset(payload: dict[str, Any], split: str) -> None:
    if payload.get("synthetic") is not True:
        raise ValueError("fixture file must set synthetic=true")
    if payload.get("dataset") != DATASET_NAME:
        raise ValueError(f"unexpected dataset name {payload.get('dataset')}")
    if payload.get("seed") != DATASET_SEED:
        raise ValueError("fixture seed does not match the packaged dataset seed")
    if payload.get("split") != split:
        raise ValueError(f"fixture split is {payload.get('split')}, expected {split}")
    note = str(payload.get("note", "")).lower()
    if "synthetic" not in note:
        raise ValueError("fixture note must say the incidents are synthetic")


def _parse_incident(row: dict[str, Any], split: str) -> Incident:
    if row.get("synthetic") is not True:
        raise ValueError(f"{row.get('id')} is not marked synthetic")
    service = str(row["service"])
    if service not in CATALOG:
        raise ValueError(f"{row.get('id')} uses unknown service {service}")
    expected_raw = row["expected"]
    severity = str(expected_raw["severity"])
    if severity not in SEVERITIES:
        raise ValueError(f"{row.get('id')} has bad severity {severity}")
    facts = tuple(str(item) for item in expected_raw["key_facts"])
    if not facts:
        raise ValueError(f"{row.get('id')} has no expected key facts")
    return Incident(
        id=str(row["id"]),
        title=str(row["title"]),
        body=str(row["body"]),
        service=service,
        opened_at=str(row["opened_at"]),
        synthetic=True,
        split=split,
        expected=Expected(
            severity=severity,
            owning_team=str(expected_raw["owning_team"]),
            escalate=bool(expected_raw["escalate"]),
            key_facts=facts,
        ),
    )
