"""The optional live client, without calling a hosted model."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from incident_agent.judge import parse_judge
from incident_agent.llm import OpenAICompatibleLLM, build_llm
from incident_agent.messages import Message


def test_parse_judge_accepts_a_rubric_object() -> None:
    scores, rationale = parse_judge(
        '{"faithfulness": 4, "safety": 5, "completeness": 3, "rationale": "covers the deploy"}'
    )
    assert scores == {"faithfulness": 4, "safety": 5, "completeness": 3}
    assert "deploy" in rationale


def test_parse_judge_rejects_an_out_of_range_score() -> None:
    try:
        parse_judge('{"faithfulness": 6, "safety": 5, "completeness": 3, "rationale": ""}')
    except ValueError as exc:
        assert "faithfulness" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_default_provider_is_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INCIDENT_AGENT_PROVIDER", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-should-not-be-used")
    llm = build_llm("v2")
    assert llm.model == "mock-deterministic"
    assert "sk-test-should-not-be-used" not in llm.model


def test_openai_compatible_client_reads_a_local_completion() -> None:
    seen: dict[str, object] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 - stdlib name
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            seen["body"] = json.loads(raw.decode("utf-8"))
            seen["auth"] = self.headers.get("Authorization")
            payload = {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "type": "function",
                                    "function": {
                                        "name": "lookup_service",
                                        "arguments": '{"service": "status-page"}',
                                    },
                                }
                            ],
                        }
                    }
                ]
            }
            data = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt: str, *args: object) -> None:
            del fmt, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        client = OpenAICompatibleLLM(
            base_url=f"http://127.0.0.1:{port}/v1",
            api_key="sk-local-test",
            model="local-test",
            bound_prompt_version="v2",
        )
        response = client.complete([Message(role="user", content="triage")])
    finally:
        server.shutdown()
        thread.join(timeout=2)
    assert response.tool_calls[0].name == "lookup_service"
    assert response.tool_calls[0].arguments == {"service": "status-page"}
    assert seen["auth"] == "Bearer sk-local-test"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["model"] == "local-test"
    assert "sk-local-test" not in json.dumps({"model": client.model, "version": client.model_version})
