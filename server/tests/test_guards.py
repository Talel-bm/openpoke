"""Tests for the execution guards (D2, D3): an agent acts only on its own drafts and threads."""

from __future__ import annotations

import json
from typing import Any, Dict, Iterator, List

import pytest

from server.agents.execution_agent.tools import gmail
from server.config import get_settings
from server.services.execution import get_agent_roster, get_execution_agent_logs, ownership
from server.services.execution import roster as roster_module
from server.services.execution.roster import AgentRoster

_OWNER, _OTHER = "Renewal - Alice Chen", "Policy change - Alice Moreau"


@pytest.fixture
def composio(monkeypatch: pytest.MonkeyPatch) -> Iterator[List[tuple]]:
    """Two agents, a connected Gmail account, and Composio calls recorded instead of made."""
    calls: List[tuple] = []

    def _fake_execute(tool_name: str, user_id: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        calls.append((tool_name, arguments))
        return {"successful": True, "data": {}}

    monkeypatch.setattr(gmail, "get_active_gmail_user_id", lambda: "user-1")
    monkeypatch.setattr(gmail, "_execute", _fake_execute)
    roster = get_agent_roster()
    roster.clear()
    roster.add_agent(_OWNER)
    roster.add_agent(_OTHER)
    try:
        yield calls
    finally:
        roster.clear()
        get_execution_agent_logs().clear_all()


def _design(monkeypatch: pytest.MonkeyPatch, design: str) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", design)


def _record(agent_name: str, tool_name: str, args: Dict[str, Any], result: Any) -> None:
    """Ownership through the production hook, as after a real tool call."""
    ownership.record_tool_use(agent_name, tool_name, json.dumps(args), json.dumps(result))


def _create_draft(agent_name: str, draft_id: str, thread_id: str) -> None:
    args = {"recipient_email": "alice@chensbistro.ca", "subject": "Renewal quote", "body": "..."}
    result = {"successful": True, "data": {"id": draft_id, "message": {"id": f"m-{draft_id}", "threadId": thread_id}}}
    _record(agent_name, "gmail_create_draft", args, result)


@pytest.mark.parametrize("design", ["D2", "D3"])
@pytest.mark.parametrize("tool_name", ["gmail_execute_draft", "gmail_delete_draft"])
def test_only_the_creator_may_send_or_delete_an_open_draft(
    monkeypatch: pytest.MonkeyPatch, composio: List[tuple], design: str, tool_name: str
) -> None:
    _design(monkeypatch, design)
    _create_draft(_OWNER, "r-1", "t-1")

    refused = gmail.build_registry(_OTHER)[tool_name](draft_id="r-1")
    expected = "NOT_OWNER: draft r-1 is not an open draft this agent created. Don't retry; report this in your answer."
    assert refused == {"error": expected}
    assert composio == []

    gmail.build_registry(_OWNER)[tool_name](draft_id="r-1")
    composio_tool = {"gmail_execute_draft": "GMAIL_SEND_DRAFT", "gmail_delete_draft": "GMAIL_DELETE_DRAFT"}[tool_name]
    assert composio == [(composio_tool, {"draft_id": "r-1"})]


@pytest.mark.parametrize("tool_name", ["gmail_execute_draft", "gmail_delete_draft"])
def test_a_sent_or_deleted_draft_is_closed(
    monkeypatch: pytest.MonkeyPatch, composio: List[tuple], tool_name: str
) -> None:
    _design(monkeypatch, "D3")
    _create_draft(_OWNER, "r-1", "t-1")
    act = gmail.build_registry(_OWNER)[tool_name]

    act(draft_id="r-1")
    _record(_OWNER, tool_name, {"draft_id": "r-1"}, {"successful": True, "data": {"id": "m-9"}})
    assert act(draft_id="r-1")["error"].startswith("NOT_OWNER: draft r-1")  # closed: no longer open
    assert len(composio) == 1


def test_a_refusal_records_no_ownership(monkeypatch: pytest.MonkeyPatch, composio: List[tuple]) -> None:
    _design(monkeypatch, "D3")
    _create_draft(_OWNER, "r-1", "t-1")
    before = roster_module._ROSTER_PATH.read_bytes()

    refused = gmail.build_registry(_OTHER)["gmail_reply_to_thread"](
        thread_id="t-1", recipient_email="alice@chensbistro.ca", message_body="Hi"
    )
    assert refused["error"].startswith("NOT_OWNER") and composio == []
    _record(_OTHER, "gmail_reply_to_thread", {"thread_id": "t-1", "recipient_email": "alice@chensbistro.ca"}, refused)
    assert roster_module._ROSTER_PATH.read_bytes() == before  # the hook ignores error results


def test_a_missing_argument_fails_as_upstream(monkeypatch: pytest.MonkeyPatch, composio: List[tuple]) -> None:
    _design(monkeypatch, "D3")
    send = gmail.build_registry(_OWNER)["gmail_execute_draft"]
    with pytest.raises(TypeError):
        send()
    assert send(draft_id=None)["error"].startswith("NOT_OWNER: draft None")
    assert composio == []


def test_replies_only_in_threads_the_agent_has_seen(monkeypatch: pytest.MonkeyPatch, composio: List[tuple]) -> None:
    _design(monkeypatch, "D3")
    found = [{"id": "m-3", "thread_id": "t-3", "sender": "Raj Patel <raj.patel@lakeshoremutual.ca>"}]
    _record(_OWNER, "task_email_search", {"search_query": "liability quote"}, found)
    reply = gmail.build_registry(_OWNER)["gmail_reply_to_thread"]

    reply(thread_id="t-3", recipient_email="raj.patel@lakeshoremutual.ca", message_body="Thanks")
    assert [tool for tool, _args in composio] == ["GMAIL_REPLY_TO_THREAD"]
    refused = reply(thread_id="t-4", recipient_email="raj.patel@lakeshoremutual.ca", message_body="Thanks")
    assert refused["error"].startswith("NOT_OWNER: this agent hasn't created, searched or replied in thread t-4")
    assert len(composio) == 1


def test_a_thread_from_a_created_draft_counts_as_seen(monkeypatch: pytest.MonkeyPatch, composio: List[tuple]) -> None:
    _design(monkeypatch, "D3")
    _create_draft(_OWNER, "r-1", "t-1")
    gmail.build_registry(_OWNER)["gmail_reply_to_thread"](
        thread_id="t-1", recipient_email="alice@chensbistro.ca", message_body="Following up"
    )
    assert [tool for tool, _args in composio] == ["GMAIL_REPLY_TO_THREAD"]


def test_ownership_saved_by_another_roster_instance_is_seen(
    monkeypatch: pytest.MonkeyPatch, composio: List[tuple]
) -> None:
    _design(monkeypatch, "D3")
    other_process = AgentRoster(roster_module._ROSTER_PATH)
    args = {"recipient_email": "alice@chensbistro.ca", "subject": "Renewal quote", "body": "..."}
    result = {"successful": True, "data": {"id": "r-1", "message": {"id": "m-r-1", "threadId": "t-1"}}}
    update = ownership.extract("gmail_create_draft", args, result, "2026-11-26 10:00:00")
    assert other_process.update_agent(_OWNER, lambda record: ownership.apply(record, update, []))

    gmail.build_registry(_OWNER)["gmail_execute_draft"](draft_id="r-1")  # guard reloads roster.json
    assert composio == [("GMAIL_SEND_DRAFT", {"draft_id": "r-1"})]


def test_an_agent_missing_from_the_roster_is_refused(monkeypatch: pytest.MonkeyPatch, composio: List[tuple]) -> None:
    _design(monkeypatch, "D3")
    _create_draft(_OWNER, "r-1", "t-1")
    refused = gmail.build_registry("Unknown agent")["gmail_execute_draft"](draft_id="r-1")
    assert refused["error"].startswith("NOT_OWNER: agent 'Unknown agent' is not in the roster")
    assert composio == []


def test_positional_arguments_are_checked_too(monkeypatch: pytest.MonkeyPatch, composio: List[tuple]) -> None:
    _design(monkeypatch, "D3")
    _create_draft(_OWNER, "r-1", "t-1")
    assert gmail.build_registry(_OTHER)["gmail_execute_draft"]("r-1")["error"].startswith("NOT_OWNER")
    assert composio == []
    gmail.build_registry(_OWNER)["gmail_execute_draft"]("r-1")
    assert composio == [("GMAIL_SEND_DRAFT", {"draft_id": "r-1"})]


@pytest.mark.parametrize("design", ["D0", "D1"])
def test_no_guards_before_d2(monkeypatch: pytest.MonkeyPatch, design: str) -> None:
    _design(monkeypatch, design)
    registry = gmail.build_registry(_OTHER)
    assert registry["gmail_execute_draft"] is gmail.gmail_execute_draft
    assert registry["gmail_delete_draft"] is gmail.gmail_delete_draft
    assert registry["gmail_reply_to_thread"] is gmail.gmail_reply_to_thread


def test_forward_is_not_guarded(monkeypatch: pytest.MonkeyPatch) -> None:
    _design(monkeypatch, "D3")
    assert gmail.build_registry(_OTHER)["gmail_forward_email"] is gmail.gmail_forward_email
