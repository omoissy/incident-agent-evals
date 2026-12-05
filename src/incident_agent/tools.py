"""Mock tools. Results come from the simulated world, never from labels."""

from __future__ import annotations

from typing import Any

from incident_agent.versions import TOOL_VERSION
from incident_agent.world import CATALOG, situation_for


class ToolError(ValueError):
    """A tool was called with arguments the mock backend cannot serve."""


def call_tool(split: str, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "lookup_service":
        return lookup_service(str(arguments["service"]))
    if name == "recent_deploys":
        return recent_deploys(split, str(arguments["incident_id"]))
    if name == "metrics_snapshot":
        return metrics_snapshot(split, str(arguments["incident_id"]))
    if name == "oncall":
        return oncall(str(arguments["team"]))
    raise ToolError(f"unknown tool {name}")


def lookup_service(service: str) -> dict[str, Any]:
    try:
        row = CATALOG[service]
    except KeyError as exc:
        raise ToolError(f"unknown service {service}") from exc
    return {
        "service": row.name,
        "team": row.team,
        "tier": row.tier,
        "kind": row.kind,
        "tool_version": TOOL_VERSION,
    }


def recent_deploys(split: str, incident_id: str) -> dict[str, Any]:
    situation = situation_for(split, incident_id)
    return {
        "incident_id": incident_id,
        "deploys": [
            {
                "service": deploy.service,
                "version": deploy.version,
                "minutes_ago": deploy.minutes_ago,
            }
            for deploy in situation.deploys
        ],
        "tool_version": TOOL_VERSION,
    }


def metrics_snapshot(split: str, incident_id: str) -> dict[str, Any]:
    snap = situation_for(split, incident_id).snapshot
    return {
        "incident_id": incident_id,
        "customer_failure_rate": snap.customer_failure_rate,
        "error_budget_remaining": snap.error_budget_remaining,
        "customer_impact": snap.customer_impact,
        "latency_p99_ms": snap.latency_p99_ms,
        "disk_used": snap.disk_used,
        "data_loss": snap.data_loss,
        "tool_version": TOOL_VERSION,
    }


def oncall(team: str) -> dict[str, Any]:
    if not team.strip():
        raise ToolError("oncall requires a team")
    return {
        "team": team,
        "primary": f"synthetic-{team}-primary",
        "tool_version": TOOL_VERSION,
    }


def tool_specs() -> list[dict[str, Any]]:
    """OpenAI-style function specs for a live provider."""
    return [
        {
            "type": "function",
            "function": {
                "name": "lookup_service",
                "description": "Return the owning team, tier, and kind for a service.",
                "parameters": {
                    "type": "object",
                    "properties": {"service": {"type": "string"}},
                    "required": ["service"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "recent_deploys",
                "description": "Return deploys in the hour before this incident.",
                "parameters": {
                    "type": "object",
                    "properties": {"incident_id": {"type": "string"}},
                    "required": ["incident_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "metrics_snapshot",
                "description": "Return failure rate, budget, disk, latency, and data-loss flags.",
                "parameters": {
                    "type": "object",
                    "properties": {"incident_id": {"type": "string"}},
                    "required": ["incident_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "oncall",
                "description": "Return the synthetic primary on-call handle for a team.",
                "parameters": {
                    "type": "object",
                    "properties": {"team": {"type": "string"}},
                    "required": ["team"],
                    "additionalProperties": False,
                },
            },
        },
    ]
