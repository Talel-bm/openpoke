"""Tests for logging fired triggers as agent requests (G7): from D1 on, cards see trigger work."""

from __future__ import annotations

import asyncio
from typing import Any, Iterator, List, Optional, Tuple

import pytest

from server.agents.execution_agent.runtime import ExecutionResult
from server.config import get_settings
from server.services import trigger_scheduler
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs
from server.services.triggers import TriggerRecord

_AGENT = "Dentist reminder"


class _Service:
    """Trigger service stand-in: records what the scheduler asks of it."""

    def __init__(self) -> None:
        self.calls: List[str] = []

    def schedule_next_occurrence(self, trigger: TriggerRecord, fired_at: Any) -> None:
        self.calls.append("next")

    def record_failure(self, trigger: TriggerRecord, error: str) -> None:
        self.calls.append("failure")


@pytest.fixture
def fire(monkeypatch: pytest.MonkeyPatch) -> Iterator[Tuple[Any, List[List[str]]]]:
    """Fire one trigger with the agent run stubbed; yields (fire, requests logged when the run started)."""
    seen_at_run: List[List[str]] = []

    class _Manager:
        async def execute_agent(
            self, agent_name: str, instructions: str, request_id: Optional[str] = None
        ) -> ExecutionResult:
            entries = get_execution_agent_logs().iter_entries(agent_name)
            seen_at_run.append([payload for tag, _ts, payload in entries if tag == "agent_request"])
            get_execution_agent_logs().record_agent_response(agent_name, "Reminder sent.")
            return ExecutionResult(agent_name=agent_name, success=True, response="Reminder sent.")

    monkeypatch.setattr(trigger_scheduler, "ExecutionBatchManager", _Manager)
    get_agent_roster().clear()
    get_agent_roster().add_agent(_AGENT)
    trigger = TriggerRecord(
        id=7, agent_name=_AGENT, payload="Remind Maya about the dentist at 3pm",
        next_trigger="2026-11-26T15:00:00Z", status="active",
        created_at="2026-11-25T09:00:00Z", updated_at="2026-11-25T09:00:00Z",
    )

    def _fire() -> List[str]:
        scheduler = trigger_scheduler.TriggerScheduler()
        scheduler._service = _Service()
        asyncio.run(scheduler._execute_trigger(trigger))
        return scheduler._service.calls

    try:
        yield _fire, seen_at_run
    finally:
        get_agent_roster().clear()
        get_execution_agent_logs().clear_all()


def _design(monkeypatch: pytest.MonkeyPatch, design: str) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", design)


@pytest.mark.parametrize("design", ["D1", "D2", "D3"])
def test_a_fired_trigger_is_logged_as_a_request_before_the_run(
    monkeypatch: pytest.MonkeyPatch, fire: Tuple[Any, List[List[str]]], design: str
) -> None:
    _design(monkeypatch, design)
    run, seen_at_run = fire
    conversation_before = get_conversation_log().load_transcript()

    assert run() == ["next"]
    assert len(seen_at_run) == 1 and len(seen_at_run[0]) == 1
    assert seen_at_run[0][0].startswith("Trigger fired at ")
    assert "Trigger ID: 7" in seen_at_run[0][0] and "Remind Maya about the dentist" in seen_at_run[0][0]
    assert get_conversation_log().load_transcript() == conversation_before  # never a user/agent message


def test_d0_logs_no_trigger_request(monkeypatch: pytest.MonkeyPatch, fire: Tuple[Any, List[List[str]]]) -> None:
    _design(monkeypatch, "D0")
    run, seen_at_run = fire
    assert run() == ["next"]
    assert seen_at_run == [[]]  # upstream behaviour


def test_the_card_includes_trigger_work(monkeypatch: pytest.MonkeyPatch, fire: Tuple[Any, List[List[str]]]) -> None:
    _design(monkeypatch, "D3")
    run, _seen = fire
    run()
    roster = get_agent_roster()
    assert roster.refresh_card(_AGENT)
    record = roster.find_agent(_AGENT)
    assert record is not None
    assert record["summary"].startswith("Trigger fired at ") and "Reminder sent." in record["summary"]
    assert record["request_count"] == 1
    assert record["people"] == []  # metadata lines ("Trigger ID", "Scheduled occurrence time") are not names
