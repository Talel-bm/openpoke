"""Tests for the ownership hook (SPEC 4.3): keys and open items from tool calls.

The repo has no recorded Composio results, so the shapes below are reconstructed:
Gmail API draft/message resources inside the envelopes upstream's own parser
handles (server/services/gmail/client.py:168-197): data, data.response_data,
items[].data, result, and bare.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Callable, Dict

import pytest

from server.config import Settings
from server.services.execution import ownership
from server.services.execution import roster as roster_module
from server.services.execution.ownership import OwnershipUpdate, apply, extract
from server.services.execution.roster import get_agent_roster

_NOW = "2026-11-25 09:00:00"
_IDENTITIES = ["Maya Okafor", "maya@okaforbrokerage.ca"]

_DRAFT = {"id": "r-111", "message": {"id": "m-111", "threadId": "t-111", "labelIds": ["DRAFT"]}}
_SENT = {"id": "m-222", "threadId": "t-111", "labelIds": ["SENT"]}

_ENVELOPES: Dict[str, Callable[[Any], Any]] = {
    "data": lambda resource: {"data": resource, "error": None, "successful": True},
    "response_data": lambda resource: {"data": {"response_data": resource}, "error": None, "successful": True},
    "items": lambda resource: {"items": [{"data": resource}]},
    "result": lambda resource: {"successful": True, "result": resource},
    "bare": lambda resource: resource,
}

_DRAFT_ARGS = {
    "recipient_email": "Alice@ChensBistro.ca",
    "subject": "Renewal quote",
    "body": "Hi Alice, ...",
    "cc": ["raj@lakeshoremutual.ca"],
}


def _record() -> dict:
    return roster_module._new_record("a12", "Renewal - Alice Chen", "2026-11-01 10:00:00")


# --- drafts ------------------------------------------------------------------


@pytest.mark.parametrize("envelope", sorted(_ENVELOPES))
def test_create_draft_records_keys_and_opens_the_draft(envelope: str) -> None:
    update = extract("gmail_create_draft", _DRAFT_ARGS, _ENVELOPES[envelope](_DRAFT), _NOW)

    assert (update.draft_ids, update.thread_ids, update.message_ids) == (["r-111"], ["t-111"], ["m-111"])
    assert update.emails == ["alice@chensbistro.ca", "raj@lakeshoremutual.ca"]
    assert update.open_drafts == [
        {"draft_id": "r-111", "to": "Alice@ChensBistro.ca", "subject": "Renewal quote", "created_at": _NOW}
    ]


@pytest.mark.parametrize(
    "result",
    [
        {"successful": False, "error": "quota exceeded", "data": _DRAFT},
        {"error": "Gmail not connected. Please connect Gmail in settings first."},
        "gmail_create_draft invocation failed",  # runtime records failures as a plain error string
        None,
    ],
)
def test_failed_calls_record_nothing(result: Any) -> None:
    for tool in ("gmail_create_draft", "gmail_execute_draft", "gmail_reply_to_thread", "createTrigger"):
        assert extract(tool, {**_DRAFT_ARGS, "draft_id": "r-111", "thread_id": "t-1"}, result, _NOW).is_empty()


def test_create_draft_with_unrecognised_result_keeps_only_what_args_prove() -> None:
    update = extract("gmail_create_draft", {**_DRAFT_ARGS, "thread_id": "t-9"}, {"data": {"weird": 1}}, _NOW)

    assert update.thread_ids == ["t-9"]
    assert update.draft_ids == [] and update.open_drafts == []  # no id: nothing to close later


@pytest.mark.parametrize("tool", ["gmail_execute_draft", "gmail_delete_draft"])
def test_sending_or_deleting_closes_the_draft_and_keeps_keys(tool: str) -> None:
    record = _record()
    apply(record, extract("gmail_create_draft", _DRAFT_ARGS, {"data": _DRAFT}, _NOW), _IDENTITIES)
    result = {"data": _SENT, "successful": True} if tool == "gmail_execute_draft" else {"data": {}, "successful": True}

    apply(record, extract(tool, {"draft_id": "r-111"}, result, _NOW), _IDENTITIES)

    assert record["open"]["drafts"] == []
    assert record["keys"]["draft_ids"] == ["r-111"]
    assert "t-111" in record["keys"]["thread_ids"]
    if tool == "gmail_execute_draft":
        assert record["keys"]["message_ids"] == ["m-111", "m-222"]


def test_creating_the_same_draft_twice_opens_it_once() -> None:
    record = _record()
    update = extract("gmail_create_draft", _DRAFT_ARGS, {"data": _DRAFT}, _NOW)

    apply(record, update, _IDENTITIES)
    apply(record, update, _IDENTITIES)

    assert len(record["open"]["drafts"]) == 1
    assert record["keys"]["draft_ids"] == ["r-111"]


# --- replies, forwards, search -----------------------------------------------


def test_reply_records_thread_and_recipients() -> None:
    args = {"thread_id": "t-5", "recipient_email": "raj@lakeshoremutual.ca", "message_body": "Thanks", "bcc": ["x@y.ca"]}

    update = extract("gmail_reply_to_thread", args, {"data": {"id": "m-6", "threadId": "t-5"}}, _NOW)

    assert (update.thread_ids, update.message_ids) == (["t-5"], ["m-6"])
    assert update.emails == ["raj@lakeshoremutual.ca", "x@y.ca"]


def test_forward_records_the_forwarded_message() -> None:
    args = {"message_id": "m-1", "recipient_email": "priya@lakeshoremutual.ca"}

    update = extract("gmail_forward_email", args, {"data": {"id": "m-9", "threadId": "t-9"}}, _NOW)

    assert update.message_ids == ["m-9", "m-1"]
    assert update.thread_ids == ["t-9"]
    assert update.emails == ["priya@lakeshoremutual.ca"]


def test_email_search_records_ids_counterparts_and_names_but_not_the_user() -> None:
    results = [
        {
            "id": "m-1",
            "thread_id": "t-1",
            "subject": "Renewal",
            "sender": "Alice Chen <alice@chensbistro.ca>",
            "recipient": "Maya Okafor <maya@okaforbrokerage.ca>",
        },
        {
            "id": "m-2",
            "thread_id": "t-1",
            "subject": "Re: Renewal",
            "sender": '"Okafor, Maya" <MAYA@okaforbrokerage.ca>',
            "recipient": "alice@chensbistro.ca, Raj Patel <raj@lakeshoremutual.ca>",
        },
    ]
    record = _record()

    apply(record, extract("task_email_search", {"search_query": "renewal"}, results, _NOW), _IDENTITIES)

    assert record["keys"]["message_ids"] == ["m-1", "m-2"]
    assert record["keys"]["thread_ids"] == ["t-1"]
    assert record["emails"] == ["alice@chensbistro.ca", "raj@lakeshoremutual.ca"]
    # The user's name is dropped with the user's address, whatever form it is written in.
    assert record["people"] == ["Alice Chen", "Raj Patel"]


# --- triggers ----------------------------------------------------------------


def _trigger_result(status: str) -> dict:
    return {"trigger_id": 7, "status": status, "next_trigger": "2026-11-27T09:00:00-05:00", "timezone": "America/Toronto"}


def test_trigger_lifecycle() -> None:
    record = _record()
    apply(record, extract("createTrigger", {"payload": "Chase Alice for the signed form"}, _trigger_result("active"), _NOW), _IDENTITIES)
    assert record["open"]["triggers"] == [
        {"trigger_id": 7, "summary": "Chase Alice for the signed form", "next": "2026-11-27T09:00:00-05:00"}
    ]

    apply(record, extract("updateTrigger", {"trigger_id": 7, "status": "paused"}, _trigger_result("paused"), _NOW), _IDENTITIES)
    assert record["open"]["triggers"] == []

    apply(record, extract("createTrigger", {"payload": "Chase Alice"}, _trigger_result("active"), _NOW), _IDENTITIES)
    apply(record, extract("updateTrigger", {"trigger_id": 7}, {**_trigger_result("active"), "next_trigger": "later"}, _NOW), _IDENTITIES)
    assert record["open"]["triggers"] == [{"trigger_id": 7, "summary": "Chase Alice", "next": "later"}]
    assert record["keys"]["trigger_ids"] == [7]


def test_trigger_without_an_integer_id_records_nothing() -> None:
    assert extract("createTrigger", {"payload": "x"}, {"trigger_id": "7", "status": "active"}, _NOW).is_empty()


def test_unknown_tools_record_nothing() -> None:
    assert extract("gmail_list_drafts", {}, {"data": _DRAFT}, _NOW).is_empty()


# --- the hook ----------------------------------------------------------------


@pytest.fixture
def singleton_roster(monkeypatch: pytest.MonkeyPatch):
    from server.services.execution import get_execution_agent_logs

    monkeypatch.setattr(ownership, "get_settings", lambda: SimpleNamespace(user_identities=list(_IDENTITIES)))
    roster = get_agent_roster()
    roster.clear()
    roster.add_agent("Renewal - Alice Chen")
    yield roster
    roster.clear()
    get_execution_agent_logs().clear_all()


def test_hook_sees_ids_the_log_truncates(singleton_roster) -> None:
    # Upstream cut tool results to 500 characters before logging; a draft id past
    # that point would be lost if ownership were taken from the log.
    from server.agents.execution_agent.agent import ExecutionAgent

    result = json.dumps({"data": {"message": {"id": "m-1", "threadId": "t-1", "snippet": "x" * 600}, "id": "r-late"}})
    assert result.index("r-late") > 500

    ExecutionAgent("Renewal - Alice Chen").record_tool_execution("gmail_create_draft", json.dumps(_DRAFT_ARGS), result)

    record = singleton_roster.get_records()[0]
    assert record["keys"]["draft_ids"] == ["r-late"]
    assert record["open"]["drafts"][0]["draft_id"] == "r-late"


def test_hook_ignores_garbage_and_never_raises(singleton_roster, monkeypatch: pytest.MonkeyPatch) -> None:
    before = singleton_roster.get_records()
    ownership.record_tool_use("Renewal - Alice Chen", "gmail_create_draft", "{not json", "also not json")
    ownership.record_tool_use("Renewal - Alice Chen", "gmail_list_drafts", "{}", json.dumps({"data": _DRAFT}))
    assert singleton_roster.get_records() == before

    def _broken_roster() -> None:
        raise RuntimeError("simulated roster failure")

    monkeypatch.setattr(ownership, "get_agent_roster", _broken_roster)
    ownership.record_tool_use("Renewal - Alice Chen", "gmail_create_draft", json.dumps(_DRAFT_ARGS), json.dumps({"data": _DRAFT}))


def test_hook_for_unknown_agent_changes_nothing(singleton_roster) -> None:
    ownership.record_tool_use("No such agent", "gmail_create_draft", json.dumps(_DRAFT_ARGS), json.dumps({"data": _DRAFT}))

    assert singleton_roster.get_agents() == ["Renewal - Alice Chen"]
    assert singleton_roster.get_records()[0]["keys"]["draft_ids"] == []


def test_user_identities_setting_parses_a_comma_separated_list() -> None:
    settings = Settings(user_identities_raw=" maya@okaforbrokerage.ca, Maya Okafor ,,")

    assert settings.user_identities == ["maya@okaforbrokerage.ca", "Maya Okafor"]
    assert Settings(user_identities_raw="").user_identities == []


def test_ownership_update_is_empty_by_default() -> None:
    assert OwnershipUpdate().is_empty()
    assert not OwnershipUpdate(trigger_ids=[1]).is_empty()
