"""Chat messages shared by the mock loop and the live provider adapter."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    call_id: str = ""


@dataclass
class Message:
    role: str
    content: str = ""
    name: str = ""
    tool_call_id: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


def incident_from_messages(messages: list[Message]) -> dict[str, Any]:
    """Pull the public incident JSON out of the user turn."""
    for message in messages:
        if message.role != "user":
            continue
        marker = "INCIDENT_JSON:"
        if marker not in message.content:
            continue
        raw = message.content.split(marker, 1)[1].strip()
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("incident payload is not an object")
        return payload
    raise ValueError("user message did not include INCIDENT_JSON")


def tool_results(messages: list[Message]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for message in messages:
        if message.role == "tool" and message.name:
            found[message.name] = json.loads(message.content)
    return found
