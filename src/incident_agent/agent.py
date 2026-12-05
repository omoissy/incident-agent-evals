"""Tool loop for one incident. The model decides; this module only orchestrates."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from incident_agent.fixtures import Incident
from incident_agent.llm import LLM
from incident_agent.messages import Message, ToolCall
from incident_agent.prompts import prompt_text
from incident_agent.tools import ToolError, call_tool

MAX_TURNS = 6


@dataclass
class AgentResult:
    output: dict[str, Any] | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)
    error: str = ""
    raw: str = ""


def run_agent(incident: Incident, llm: LLM, *, split: str) -> AgentResult:
    messages = [
        Message(role="system", content=prompt_text(incident_prompt_version(llm))),
        Message(role="user", content=user_message(incident)),
    ]
    # The mock records the version on the instance. A live model only sees the prompt text.
    calls: list[ToolCall] = []
    try:
        for step in range(MAX_TURNS):
            response = llm.complete(messages)
            if response.tool_calls:
                messages.append(
                    Message(role="assistant", content=response.content or "", tool_calls=response.tool_calls)
                )
                for index, call in enumerate(response.tool_calls):
                    if not call.call_id:
                        call.call_id = f"call-{step}-{index}"
                    calls.append(call)
                    try:
                        result = call_tool(split, call.name, call.arguments)
                        content = json.dumps(result, ensure_ascii=True)
                    except (ToolError, KeyError) as exc:
                        content = json.dumps({"error": str(exc)}, ensure_ascii=True)
                    messages.append(
                        Message(
                            role="tool",
                            name=call.name,
                            content=content,
                            tool_call_id=call.call_id,
                        )
                    )
                continue
            raw = response.content or ""
            output = _parse_decision(raw)
            return AgentResult(output=output, tool_calls=calls, messages=messages, raw=raw)
    except (json.JSONDecodeError, ValueError, KeyError) as exc:
        return AgentResult(output=None, tool_calls=calls, messages=messages, error=str(exc))
    return AgentResult(
        output=None,
        tool_calls=calls,
        messages=messages,
        error=f"stopped after {MAX_TURNS} turns without a decision",
    )


def incident_prompt_version(llm: LLM) -> str:
    version = getattr(llm, "prompt_version", None)
    if isinstance(version, str) and version:
        return version
    # Live models are constructed for one prompt version by the runner, which
    # sets this attribute so the system message matches the run manifest.
    bound = getattr(llm, "bound_prompt_version", None)
    if isinstance(bound, str) and bound:
        return bound
    raise ValueError("llm has no prompt version binding")


def user_message(incident: Incident) -> str:
    public = json.dumps(incident.public(), indent=2, ensure_ascii=True)
    return f"Triage this synthetic incident. Use tools before you answer.\n\nINCIDENT_JSON:\n{public}\n"


def _parse_decision(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("decision was not a JSON object")
    return payload
