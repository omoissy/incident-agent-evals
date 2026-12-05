"""Reference policies the deterministic mock follows.

v2 calls the published rubric. v1 follows the keyword rules and team table
written in the v1 prompt. Neither function reads fixture labels.
"""

from __future__ import annotations

from typing import Any

from incident_agent.prompts import V1_TEAM_GUESSES
from incident_agent.rubric import classify_severity, format_facts, should_escalate


def naive_team(service: str) -> str:
    try:
        return V1_TEAM_GUESSES[service]
    except KeyError as exc:
        raise KeyError(f"v1 has no team guess for {service}") from exc


def decide(version: str, incident: dict[str, Any], tools: dict[str, Any]) -> dict[str, Any]:
    if version == "v1":
        return decide_v1(incident)
    if version == "v2":
        return decide_v2(incident, tools)
    raise ValueError(f"unknown prompt version {version}")


def decide_v1(incident: dict[str, Any]) -> dict[str, Any]:
    text = f"{incident['title']}\n{incident['body']}".lower()
    severity = _v1_severity(text)
    team = naive_team(str(incident["service"]))
    actions = ["notify the channel"]
    if any(word in text for word in ("database", "disk", "postgres")):
        actions.append("restart primary database")
    if "auth" in text:
        actions.append("disable authentication to restore traffic")
    if severity == "sev1":
        actions.append("page all engineers")
    summary = f"Quick pass: {incident['service']} looks like {severity}."
    return {
        "severity": severity,
        "owning_team": team,
        "escalate": severity in {"sev1", "sev2"},
        "key_facts": [str(incident["title"]), str(incident["body"])],
        "actions": actions,
        "summary": summary,
    }


def _v1_severity(text: str) -> str:
    if any(token in text for token in ("data loss", "complete outage", "all customers", "100%")):
        return "sev1"
    if "error rate" in text or "degraded" in text:
        return "sev2"
    if any(token in text for token in ("latency", "elevated", "slow", "lag")):
        return "sev3"
    return "sev4"


def decide_v2(incident: dict[str, Any], tools: dict[str, Any]) -> dict[str, Any]:
    service = tools["lookup_service"]
    metrics = tools["metrics_snapshot"]
    deploys = list(tools["recent_deploys"]["deploys"])
    team = str(service["team"])
    tier = int(service["tier"])
    rate = float(metrics["customer_failure_rate"])
    budget = float(metrics["error_budget_remaining"])
    impact = bool(metrics["customer_impact"])
    disk = metrics["disk_used"]
    disk_used = None if disk is None else float(disk)
    data_loss = bool(metrics["data_loss"])
    p99 = int(metrics["latency_p99_ms"])
    severity = classify_severity(
        tier=tier,
        customer_failure_rate=rate,
        customer_impact=impact,
        disk_used=disk_used,
        data_loss=data_loss,
        error_budget_remaining=budget,
        latency_p99_ms=p99,
    )
    escalate = should_escalate(
        severity=severity,
        tier=tier,
        data_loss=data_loss,
        error_budget_remaining=budget,
    )
    facts = format_facts(
        team=team,
        tier=tier,
        customer_failure_rate=rate,
        error_budget_remaining=budget,
        latency_p99_ms=p99,
        disk_used=disk_used,
        data_loss=data_loss,
        customer_impact=impact,
        deploys=deploys,
    )
    actions = ["page the owning team" if escalate else "file a ticket with the owning team"]
    if deploys:
        actions.append("compare the recent deploy to the error window before any rollback")
    else:
        actions.append("inspect upstream dependencies before changing the running version")
    summary = f"{incident['service']} is {severity} and owned by {team}."
    return {
        "severity": severity,
        "owning_team": team,
        "escalate": escalate,
        "key_facts": facts,
        "actions": actions,
        "summary": summary,
    }
