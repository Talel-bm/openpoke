"""Tests for the execution agent's history in its prompt: full tool logs (G4) and the history limit (O5)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from server.agents.execution_agent import agent as agent_module
from server.agents.execution_agent import runtime as runtime_module
from server.agents.execution_agent.agent import ExecutionAgent
from server.services.execution import log_store as log_store_module
from server.services.execution.log_store import ExecutionAgentLogStore


@pytest.fixture
def logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ExecutionAgentLogStore:
    """A log store in a temp dir with a fixed clock, used by every ExecutionAgent built in the test."""
    monkeypatch.setattr(log_store_module, "now_in_user_timezone", lambda _fmt: "2026-11-25 09:00:00")
    store = ExecutionAgentLogStore(tmp_path / "logs")
    monkeypatch.setattr(agent_module, "get_execution_agent_logs", lambda: store)
    monkeypatch.setattr(agent_module, "record_tool_use", lambda *_args: None)  # ownership has its own tests
    return store


def _history(name: str, limit: object = None) -> str:
    return ExecutionAgent(name, conversation_limit=limit).build_system_prompt_with_history().split("# Execution History\n\n", 1)[1]


# Realistic tool payloads: JSON with escaped line breaks, markup characters, and an id past character 500.
_ARGS = json.dumps({"recipient_email": "alice@chensbistro.ca", "body": "Hi Alice,\n\nThe <renewal> quote & terms.\n" * 6})
_RESULT = json.dumps({"messages": [{"id": f"m{i}", "snippet": "Re: renewal\nThanks & regards " * 3} for i in range(8)]})


def _run(logs: ExecutionAgentLogStore, name: str, request: str, response: str) -> None:
    logs.record_request(name, request)
    ExecutionAgent(name).record_tool_execution("task_email_search", _ARGS, _RESULT)
    logs.record_agent_response(name, response)


def test_log_keeps_tool_arguments_and_results_whole(logs: ExecutionAgentLogStore) -> None:
    ExecutionAgent("Renewal").record_tool_execution("task_email_search", _ARGS, _RESULT)

    payloads = [payload for _tag, _ts, payload in logs.iter_entries("Renewal")]

    assert len(_ARGS) > 200 and len(_RESULT) > 500
    # The log store reads JSON's escaped line breaks back as line breaks (as upstream did).
    expected = [f"Calling task_email_search with: {_ARGS}", f"task_email_search: {_RESULT}"]
    assert payloads == [payload.replace("\\n", "\n") for payload in expected]
    assert '"m7"' in payloads[1]  # the last id, far past character 500


def test_whole_history_prompt_equals_upstream_prompt(logs: ExecutionAgentLogStore) -> None:
    """With no limit, a full log gives the prompt an upstream-cut log of the same calls gave."""
    _run(logs, "Full", "Find Alice's emails", "Found 8.")
    logs.record_request("Upstream", "Find Alice's emails")
    # Exactly what upstream's record_tool_execution wrote.
    logs.record_action("Upstream", f"Calling task_email_search with: {_ARGS[:200]}")
    logs.record_tool_response("Upstream", "task_email_search", _RESULT[:500])
    logs.record_agent_response("Upstream", "Found 8.")

    assert _history("Full") == logs.load_transcript("Upstream")
    assert _history("Full", limit=0) == _history("Full")


def test_old_logs_cut_by_upstream_load_unchanged(logs: ExecutionAgentLogStore) -> None:
    logs.record_request("Old", "Find Alice's emails")
    logs.record_action("Old", f"Calling task_email_search with: {_ARGS[:200]}")
    logs.record_tool_response("Old", "task_email_search", _RESULT[:500])

    assert _history("Old") == logs.load_transcript("Old")


def test_limit_keeps_last_requests_in_full_and_one_line_for_each_older(logs: ExecutionAgentLogStore) -> None:
    for number in range(1, 6):
        _run(logs, "Renewal", f"Request {number}", f"Result {number}")
    logs.record_request("Renewal", "Request 6")  # no response yet

    history = _history("Renewal", limit=2)
    lines = history.splitlines()

    assert [line for line in lines if line.startswith("<earlier_request")] == [
        f'<earlier_request timestamp="2026-11-25 09:00:00">Request {n} | result: Result {n}</earlier_request>'
        for n in range(1, 5)
    ]
    assert [line for line in lines if line.startswith("<agent_request")] == [
        '<agent_request timestamp="2026-11-25 09:00:00">Request 5</agent_request>',
        '<agent_request timestamp="2026-11-25 09:00:00">Request 6</agent_request>',
    ]
    assert history.count("<agent_action") == 1  # only request 5's tool call; older ones are left out
    assert lines[0].startswith("<earlier_request") and lines[-1].startswith("<agent_request")


def test_earlier_lines_are_trimmed_and_say_when_there_was_no_result(logs: ExecutionAgentLogStore) -> None:
    logs.record_request("Renewal", "Quote " + "details " * 60)
    logs.record_request("Renewal", "Latest")

    line = _history("Renewal", limit=1).splitlines()[0]

    assert line.endswith("... | result: none</earlier_request>")
    assert len(line) < 260


def test_limit_at_or_above_request_count_keeps_everything(logs: ExecutionAgentLogStore) -> None:
    for number in range(1, 4):
        _run(logs, "Renewal", f"Request {number}", f"Result {number}")

    assert _history("Renewal", limit=3) == _history("Renewal")


def test_runtime_uses_the_history_limit_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = SimpleNamespace(openrouter_api_key="test-key", execution_agent_model="m", agent_history_limit=4)
    monkeypatch.setattr(runtime_module, "get_settings", lambda: settings)

    assert runtime_module.ExecutionAgentRuntime("Renewal").agent.conversation_limit == 4
