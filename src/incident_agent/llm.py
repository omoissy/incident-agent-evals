"""Deterministic mock model, plus an optional OpenAI-compatible client."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Protocol
from urllib import error, request

from incident_agent.messages import (
    LLMResponse,
    Message,
    ToolCall,
    incident_from_messages,
    tool_results,
)
from incident_agent.policy import decide, naive_team
from incident_agent.tools import tool_specs
from incident_agent.versions import MOCK_MODEL, MOCK_MODEL_VERSION


class ProviderError(RuntimeError):
    """The live provider is misconfigured or returned an unusable response."""


class LLM(Protocol):
    model: str
    model_version: str

    def complete(self, messages: list[Message]) -> LLMResponse:
        """Return either tool calls or a final assistant message."""


@dataclass
class MockLLM:
    """Hand-written stand-in for a model that followed the selected prompt.

    It does not read expected labels. v1 and v2 differ only in `decide`.
    """

    prompt_version: str
    model: str = MOCK_MODEL
    model_version: str = MOCK_MODEL_VERSION

    def complete(self, messages: list[Message]) -> LLMResponse:
        incident = incident_from_messages(messages)
        have = tool_results(messages)
        if "lookup_service" not in have or "metrics_snapshot" not in have or "recent_deploys" not in have:
            return LLMResponse(
                content=None,
                tool_calls=[
                    ToolCall("lookup_service", {"service": incident["service"]}, "lookup"),
                    ToolCall("recent_deploys", {"incident_id": incident["id"]}, "deploys"),
                    ToolCall("metrics_snapshot", {"incident_id": incident["id"]}, "metrics"),
                ],
            )
        if "oncall" not in have:
            if self.prompt_version == "v2":
                team = str(have["lookup_service"]["team"])
            else:
                team = naive_team(str(incident["service"]))
            return LLMResponse(content=None, tool_calls=[ToolCall("oncall", {"team": team}, "oncall")])
        decision = decide(self.prompt_version, incident, have)
        return LLMResponse(content=json.dumps(decision, ensure_ascii=True), tool_calls=[])


@dataclass
class OpenAICompatibleLLM:
    """Chat-completions client. The API key stays on the instance and out of manifests."""

    base_url: str
    api_key: str
    model: str
    bound_prompt_version: str = ""
    model_version: str = ""
    timeout_s: float = 30.0

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")
        if not self.model_version:
            self.model_version = self.model

    def complete(self, messages: list[Message]) -> LLMResponse:
        body = {
            "model": self.model,
            "temperature": 0,
            "messages": [_wire_message(message) for message in messages],
            "tools": tool_specs(),
        }
        raw = self._post("/chat/completions", body)
        try:
            choice = raw["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("provider response did not include choices[0].message") from exc
        tool_calls = []
        for call in choice.get("tool_calls") or []:
            function = call.get("function") or {}
            arguments = function.get("arguments") or "{}"
            if isinstance(arguments, str):
                parsed = json.loads(arguments)
            else:
                parsed = arguments
            tool_calls.append(
                ToolCall(
                    name=str(function.get("name", "")),
                    arguments=parsed if isinstance(parsed, dict) else {},
                    call_id=str(call.get("id", "")),
                )
            )
        content = choice.get("content")
        text = content if isinstance(content, str) else None
        return LLMResponse(content=text, tool_calls=tool_calls)

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = request.Request(
            self.base_url + path,
            data=data,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self.timeout_s) as response:
                parsed = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            detail = detail.replace(self.api_key, "[redacted]")
            raise ProviderError(f"provider HTTP {exc.code}: {detail}") from exc
        except error.URLError as exc:
            raise ProviderError(f"provider request failed: {exc.reason}") from exc
        if not isinstance(parsed, dict):
            raise ProviderError("provider response was not a JSON object")
        return parsed


def _wire_message(message: Message) -> dict[str, Any]:
    if message.role == "tool":
        return {
            "role": "tool",
            "tool_call_id": message.tool_call_id,
            "content": message.content,
        }
    if message.role == "assistant" and message.tool_calls:
        return {
            "role": "assistant",
            "content": message.content or None,
            "tool_calls": [
                {
                    "id": call.call_id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments, ensure_ascii=True),
                    },
                }
                for call in message.tool_calls
            ],
        }
    return {"role": message.role, "content": message.content}


def build_llm(prompt_version: str) -> LLM:
    provider = os.environ.get("INCIDENT_AGENT_PROVIDER", "mock").strip().lower() or "mock"
    if provider == "mock":
        return MockLLM(prompt_version=prompt_version)
    if provider == "openai":
        key = os.environ.get("INCIDENT_AGENT_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ProviderError("Set OPENAI_API_KEY or INCIDENT_AGENT_API_KEY to use INCIDENT_AGENT_PROVIDER=openai")
        return OpenAICompatibleLLM(
            base_url=os.environ.get("INCIDENT_AGENT_BASE_URL", "https://api.openai.com/v1"),
            api_key=key,
            model=os.environ.get("INCIDENT_AGENT_MODEL", "gpt-4o-mini"),
            bound_prompt_version=prompt_version,
        )
    raise ProviderError(f"unknown INCIDENT_AGENT_PROVIDER {provider!r}; use mock or openai")


def judge_enabled_from_env() -> bool:
    raw = os.environ.get("INCIDENT_AGENT_JUDGE", "")
    return raw.strip().lower() in {"1", "true", "yes", "on"}
