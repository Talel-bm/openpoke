"""Tests for archiving idle agents (O2): never with open items, undone by a run, still found by keys."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List

import pytest

from server.agents.execution_agent import batch_manager as batch_manager_module
from server.agents.execution_agent.batch_manager import ExecutionBatchManager
from server.agents.execution_agent.runtime import ExecutionResult
from server.services.execution import roster as roster_module
from server.services.execution.log_store import ExecutionAgentLogStore
from server.services.execution.resolver import resolve
from server.services.execution.roster import AgentRoster, get_agent_roster
from server.services.execution.search import search, select_view

_NOW = "2026-11-25 09:00:00"
_OLD = "2026-10-01 09:00:00"  # 55 days before _NOW
_RECENT = "2026-11-10 09:00:00"  # 15 days before _NOW


@pytest.fixture(autouse=True)
def _fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_now", lambda: _NOW)


def _record(agent_id: str, last_active_at: str, **open_items: list) -> dict:
    record = roster_module._new_record(agent_id, f"Agent {agent_id}", last_active_at)
    record["open"].update(open_items)
    return record


def _roster(tmp_path: Path, records: List[dict]) -> AgentRoster:
    roster = AgentRoster(tmp_path / "roster.json", log_store=ExecutionAgentLogStore(tmp_path / "logs"))
    assert roster.set_records(records)
    return roster


def _status(roster: AgentRoster) -> dict:
    return {record["id"]: record["status"] for record in roster.get_records()}


def test_archives_only_idle_agents_without_open_items(tmp_path: Path) -> None:
    draft = {"draft_id": "r-1", "to": "alice@chensbistro.ca", "subject": "Renewal quote", "created_at": _OLD}
    trigger = {"trigger_id": 7, "summary": "Remind me", "next": "2026-12-01 09:00"}
    roster = _roster(tmp_path, [
        _record("a1", _OLD),
        _record("a2", _RECENT),
        _record("a3", _OLD, drafts=[draft]),
        _record("a4", _OLD, triggers=[trigger]),
        _record("a5", ""),  # activity unknown
    ])

    assert roster.archive_inactive(30) == ["Agent a1"]

    assert _status(roster) == {"a1": "archived", "a2": "active", "a3": "active", "a4": "active", "a5": "active"}
    assert _status(AgentRoster(tmp_path / "roster.json")) == _status(roster)  # saved


def test_only_a_change_is_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    roster = _roster(tmp_path, [_record("a1", "2020-01-01 09:00:00")])
    writes: List[int] = []
    write = roster._write_records
    monkeypatch.setattr(roster, "_write_records", lambda records: (writes.append(1), write(records)))

    assert roster.archive_inactive(0) == []
    assert roster.archive_inactive(30) == ["Agent a1"]
    assert roster.archive_inactive(30) == []  # already archived: nothing to do

    assert len(writes) == 1


def test_a_bad_cutoff_skips_archiving_instead_of_raising(tmp_path: Path) -> None:
    roster = _roster(tmp_path, [_record("a1", _OLD)])

    assert roster.archive_inactive(10**9) == []  # past datetime's range
    assert _status(roster) == {"a1": "active"}


def test_a_run_makes_an_archived_agent_active_again(tmp_path: Path) -> None:
    roster = _roster(tmp_path, [_record("a1", _OLD)])
    roster.archive_inactive(30)

    assert roster.refresh_card("Agent a1")

    assert _status(roster) == {"a1": "active"}


def test_archived_agents_leave_the_view_but_search_and_keys_still_find_them(tmp_path: Path) -> None:
    owner = _record("a1", _OLD)
    owner["emails"] = ["alice@chensbistro.ca"]
    roster = _roster(tmp_path, [owner, _record("a2", _RECENT)])
    roster.archive_inactive(30)
    records = roster.get_records()

    assert [r["id"] for r in select_view(records, "alice", hot_size=3, k=8)[0]] == ["a2"]
    assert [r["id"] for r in search(records, "Agent a1", limit=10)] == ["a2"]
    assert [r["id"] for r in search(records, "Agent a1", limit=10, include_archived=True)][0] == "a1"
    assert [c.agent_id for c in resolve("Reply to alice@chensbistro.ca", "", records, 0.8)] == ["a1"]


class _FakeRuntime:
    def __init__(self, agent_name: str) -> None:
        self.agent_name = agent_name

    async def execute(self, instructions: str) -> ExecutionResult:
        return ExecutionResult(agent_name=self.agent_name, success=True, response="Done.")


def test_each_run_archives_idle_agents(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(batch_manager_module, "ExecutionAgentRuntime", _FakeRuntime)
    manager = ExecutionBatchManager()
    monkeypatch.setattr(manager, "_dispatch_to_interaction_agent", lambda *_a: asyncio.sleep(0))
    from server.services.execution import get_execution_agent_logs

    roster, logs = get_agent_roster(), get_execution_agent_logs()
    roster.clear()
    try:
        roster.set_records([_record("a1", _OLD), dict(_record("a2", _OLD), status="archived")])
        logs.record_request("Agent a2", "Book a cleaning")  # as send_message_to_agent does before the run

        asyncio.run(manager.execute_agent("Agent a2", "Book a cleaning"))

        assert _status(roster) == {"a1": "archived", "a2": "active"}
    finally:
        roster.clear()
        logs.clear_all()
