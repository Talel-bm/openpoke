"""Tests for the version 2 agent registry: v1 migration, slug uniqueness (G3), ids."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Iterator

import pytest
from filelock import FileLock, Timeout

from server.config import get_settings
from server.services.execution import log_store as log_store_module
from server.services.execution import roster as roster_module
from server.services.execution.log_store import ExecutionAgentLogStore
from server.services.execution.roster import AgentRoster, get_agent_roster

_NOW = "2026-11-25 09:00:00"

# A migrated v1 roster, byte for byte. The name has a non-ASCII letter to pin the
# encoding; LF newlines and no trailing newline on every platform.
_GOLDEN_MIGRATED = r'''{
  "version": 2,
  "agents": [
    {
      "id": "a1",
      "name": "Renewal - Caf\u00e9 Chen",
      "slug": "renewal-caf\u00e9-chen",
      "created_at": "2026-11-25 09:00:00",
      "last_active_at": "2026-11-25 09:00:00",
      "request_count": 0,
      "status": "active",
      "summary": "",
      "people": [],
      "emails": [],
      "keys": {
        "thread_ids": [],
        "message_ids": [],
        "draft_ids": [],
        "trigger_ids": []
      },
      "open": {
        "drafts": [],
        "triggers": []
      }
    }
  ]
}'''


@pytest.fixture(autouse=True)
def _fixed_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_now", lambda: _NOW)


def _roster(path: Path) -> AgentRoster:
    return AgentRoster(path, log_store=ExecutionAgentLogStore(path.parent / "logs"))


def _write_v1(path: Path, names: list[str]) -> None:
    # Upstream wrote the v1 roster with json.dump(agents, f, indent=2).
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(names, indent=2))


def _lock_for(path: Path) -> FileLock:
    return FileLock(str(path.with_name(path.name + ".lock")))


def _records_on_disk(path: Path) -> list[dict]:
    return json.loads(path.read_text())["agents"]


def test_v1_roster_migrates_to_golden_v2_bytes(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    _write_v1(path, ["Renewal - Caf\u00e9 Chen"])

    roster = _roster(path)

    assert path.read_bytes() == _GOLDEN_MIGRATED.encode("ascii")
    assert roster.get_agents() == ["Renewal - Caf\u00e9 Chen"]


def test_migration_keeps_names_and_order_and_mints_ids_in_order(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    _write_v1(path, ["Zeta task", "Alpha task", "Mid task"])

    roster = _roster(path)

    assert roster.get_agents() == ["Zeta task", "Alpha task", "Mid task"]
    assert [(r["id"], r["name"]) for r in _records_on_disk(path)] == [
        ("a1", "Zeta task"),
        ("a2", "Alpha task"),
        ("a3", "Mid task"),
    ]


def test_migration_is_deterministic(tmp_path: Path) -> None:
    # Two processes migrating the same v1 file must mint the same ids (no
    # randomness or global counters), so whichever write wins, ids agree.
    first, second = tmp_path / "one" / "roster.json", tmp_path / "two" / "roster.json"
    for path in (first, second):
        _write_v1(path, ["Renewal - Alice Chen", "Dentist", "Gym"])
        _roster(path)

    assert first.read_bytes() == second.read_bytes()


def test_migration_merges_names_that_share_a_slug(tmp_path: Path) -> None:
    # Upstream kept both names, but they already shared one log file (G3).
    path = tmp_path / "roster.json"
    _write_v1(path, ["Email to Bob", "Dentist", "email to bob!"])

    roster = _roster(path)

    assert roster.get_agents() == ["Email to Bob", "Dentist"]
    assert [r["id"] for r in _records_on_disk(path)] == ["a1", "a2"]


def test_migration_takes_timestamps_and_request_count_from_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "roster.json"
    logs = ExecutionAgentLogStore(tmp_path / "logs")
    times: Iterator[str] = iter(["2026-10-01 08:00:00", "2026-10-01 08:01:00", "2026-11-02 17:30:00"])
    monkeypatch.setattr(log_store_module, "now_in_user_timezone", lambda _fmt: next(times))
    logs.record_request("Renewal - Alice Chen", "Draft the renewal quote")
    logs.record_agent_response("Renewal - Alice Chen", "Draft created")
    logs.record_request("Renewal - Alice Chen", "Send it")
    _write_v1(path, ["Renewal - Alice Chen", "No log yet"])

    records = AgentRoster(path, log_store=logs).get_records()

    assert (records[0]["created_at"], records[0]["last_active_at"], records[0]["request_count"]) == (
        "2026-10-01 08:00:00",
        "2026-11-02 17:30:00",
        2,
    )
    assert (records[1]["created_at"], records[1]["last_active_at"], records[1]["request_count"]) == (_NOW, _NOW, 0)


class _WriteLockProbe(AgentRoster):
    """Fails if roster.json is written without the file lock held."""

    def _write_atomic(self, content: str) -> None:
        probe = FileLock(str(self._lock_path), timeout=0)
        try:
            probe.acquire()
        except Timeout:
            pass  # held by the writer, as required
        else:
            probe.release()
            raise AssertionError("roster.json written without holding the roster lock")
        super()._write_atomic(content)


def test_migration_is_written_under_the_lock(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    _write_v1(path, ["Renewal - Alice Chen"])

    roster = _WriteLockProbe(path, log_store=ExecutionAgentLogStore(tmp_path / "logs"))

    assert _records_on_disk(path)[0]["id"] == "a1"
    assert roster.get_agents() == ["Renewal - Alice Chen"]


def test_failed_migration_write_keeps_v1_file_and_migrated_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "roster.json"
    _write_v1(path, ["Renewal - Alice Chen"])
    before = path.read_bytes()

    def _fail(*_args: object) -> None:
        raise OSError("simulated replace failure")

    with monkeypatch.context() as patch:
        patch.setattr(roster_module, "_replace_with_retry", _fail)
        roster = _roster(path)

    assert path.read_bytes() == before
    assert roster.get_records()[0]["id"] == "a1"

    roster.load()  # the next load retries the migration
    assert _records_on_disk(path)[0]["id"] == "a1"


def test_migration_under_held_lock_keeps_v1_file_and_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 0.05)
    path = tmp_path / "roster.json"
    roster = _roster(path)
    roster.add_agent("In memory")
    _write_v1(path, ["Renewal - Alice Chen"])
    before = path.read_bytes()

    with _lock_for(path):
        roster.load()

    assert path.read_bytes() == before
    assert roster.get_agents() == ["In memory"]


class _WriteCounter(AgentRoster):
    writes = 0

    def _write_atomic(self, content: str) -> None:
        self.writes += 1
        super()._write_atomic(content)


def test_add_agent_with_existing_slug_returns_existing_record(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    roster = _WriteCounter(path, log_store=ExecutionAgentLogStore(tmp_path / "logs"))
    first = roster.add_agent("Email to Bob")
    writes_before = roster.writes

    second = roster.add_agent("email to bob!")

    assert first is not None and second is not None
    assert second["id"] == first["id"] == "a1"
    assert second["name"] == "Email to Bob"
    assert roster.get_agents() == ["Email to Bob"]
    assert len(_records_on_disk(path)) == 1
    assert roster.writes == writes_before  # nothing changed, so nothing written


def test_find_agent_matches_by_slug(tmp_path: Path) -> None:
    roster = _roster(tmp_path / "roster.json")
    roster.add_agent("Email to Bob")

    found = roster.find_agent("  EMAIL to bob?? ")

    assert found is not None and found["id"] == "a1"
    assert roster.find_agent("Email to Bobby") is None


def test_ids_continue_past_the_highest_and_are_never_reused(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    path.write_text(json.dumps({"version": 2, "agents": [{"id": "a1", "name": "One"}, {"id": "a5", "name": "Five"}]}))
    roster = _roster(path)

    added = roster.add_agent("Six")

    assert added is not None and added["id"] == "a6"
    assert [r["id"] for r in _records_on_disk(path)] == ["a1", "a5", "a6"]


def test_v2_records_missing_fields_get_defaults_without_rewriting(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    stored = {"id": "a1", "name": "Bob", "keys": {"draft_ids": ["d1"]}, "open": {"triggers": [{"trigger_id": 7}]}}
    path.write_text(json.dumps({"version": 2, "agents": [stored]}))
    before = path.read_bytes()

    record = _roster(path).get_records()[0]

    assert record["slug"] == "bob"
    assert (record["created_at"], record["request_count"], record["status"], record["people"]) == ("", 0, "active", [])
    assert record["keys"] == {"thread_ids": [], "message_ids": [], "draft_ids": ["d1"], "trigger_ids": []}
    assert record["open"] == {"drafts": [], "triggers": [{"trigger_id": 7}]}
    assert path.read_bytes() == before  # a plain load never rewrites a v2 file


def test_v2_wrong_typed_fields_fall_back_to_defaults(tmp_path: Path) -> None:
    # Later code appends to lists and adds to counts; a bad value must not crash it.
    path = tmp_path / "roster.json"
    stored = {
        "id": "a1",
        "name": "Bob",
        "slug": "stale-slug",
        "request_count": "3",
        "people": None,
        "emails": "bob@example.com",
        "created_at": None,
        "keys": {"draft_ids": "d1", "thread_ids": ["t1"]},
        "open": [],
        "extra": "kept",
    }
    path.write_text(json.dumps({"version": 2, "agents": [stored]}))

    record = _roster(path).get_records()[0]

    assert (record["slug"], record["request_count"], record["people"], record["emails"]) == ("bob", 0, [], [])
    assert record["created_at"] == ""
    assert record["keys"] == {"thread_ids": ["t1"], "message_ids": [], "draft_ids": [], "trigger_ids": []}
    assert record["open"] == {"drafts": [], "triggers": []}
    assert record["extra"] == "kept"


def test_non_numeric_ids_are_skipped_when_minting(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    odd_ids = [
        {"id": "a" + chr(0xB2), "name": "Superscript two"},  # isdigit() is True, int() fails
        {"id": "custom", "name": "Custom"},
        {"id": "a2", "name": "Two"},
    ]
    path.write_text(json.dumps({"version": 2, "agents": odd_ids}))

    added = _roster(path).add_agent("Next")

    assert added is not None and added["id"] == "a3"


@pytest.mark.parametrize(
    "content",
    [
        {"version": 3, "agents": []},
        {"agents": []},
        {"version": 2, "agents": [{"name": "No id"}]},
    ],
)
def test_unsupported_roster_is_never_overwritten(tmp_path: Path, content: dict) -> None:
    # A newer or malformed registry may hold ownership data; dropping it would be silent loss.
    path = tmp_path / "roster.json"
    path.write_text(json.dumps(content))
    before = path.read_bytes()
    roster = _roster(path)

    assert roster.add_agent("New agent") is None
    assert path.read_bytes() == before
    assert roster.get_agents() == []


def test_unparseable_roster_is_copied_aside_before_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    path.write_text("{not json")
    roster = _roster(path)

    added = roster.add_agent("New agent")

    backups = list(tmp_path.glob("roster.json.corrupt-*"))
    assert added is not None
    assert len(backups) == 1 and backups[0].read_text() == "{not json"
    assert [r["name"] for r in _records_on_disk(path)] == ["New agent"]


def test_repeated_corruption_never_overwrites_a_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "now_in_user_timezone", lambda _fmt: "20261125-090000")  # same second
    path = tmp_path / "roster.json"
    roster = _roster(path)
    for content in ("{first", "{second"):
        path.write_text(content)
        assert roster.add_agent(f"After {content}") is not None

    assert sorted(p.read_text() for p in tmp_path.glob("roster.json.corrupt-*")) == ["{first", "{second"]


def test_failed_backup_leaves_unparseable_roster_untouched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "roster.json"
    path.write_text("{not json")
    roster = _roster(path)

    def _fail(*_args: object) -> None:
        raise OSError("simulated: disk full")

    monkeypatch.setattr(roster_module.shutil, "copyfile", _fail)

    assert roster.add_agent("New agent") is None
    assert path.read_text() == "{not json"


def test_add_agent_checks_disk_not_stale_memory(tmp_path: Path) -> None:
    # Upstream skipped the write when the name was in memory; another
    # instance's clear() could leave the agent missing from disk for good.
    path = tmp_path / "roster.json"
    first, second = _roster(path), _roster(path)
    first.add_agent("Renewal - Alice Chen")
    second.clear()

    first.add_agent("Renewal - Alice Chen")

    assert [r["name"] for r in _records_on_disk(path)] == ["Renewal - Alice Chen"]


def test_send_message_to_agent_reports_slug_match_as_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    from server.agents.interaction_agent import tools
    from server.services.execution import get_execution_agent_logs

    executed: list[str] = []

    async def _fake_execute(agent_name: str, instructions: str) -> SimpleNamespace:
        executed.append(agent_name)
        return SimpleNamespace(success=True)

    monkeypatch.setattr(get_settings(), "routing_design", "D0")  # upstream: an unknown name creates an agent
    monkeypatch.setattr(tools._EXECUTION_BATCH_MANAGER, "execute_agent", _fake_execute)
    roster = get_agent_roster()
    roster.clear()

    async def _dispatch_both() -> tuple:
        first = tools.send_message_to_agent("Email to Bob", "Draft a reply")
        second = tools.send_message_to_agent("email to bob!", "Send it")
        for _ in range(3):
            await asyncio.sleep(0)  # let the dispatched tasks run
        return first, second

    try:
        first, second = asyncio.run(_dispatch_both())
        assert first.payload["new_agent_created"] is True
        assert second.payload["new_agent_created"] is False
        assert roster.get_agents() == ["Email to Bob"]
        assert executed == ["Email to Bob", "email to bob!"]  # same slug, same log file
    finally:
        roster.clear()
        get_execution_agent_logs().clear_all()


def test_d0_render_is_unchanged_names_only(monkeypatch: pytest.MonkeyPatch) -> None:
    # D0 must render the v2 registry exactly as upstream rendered the v1 list.
    from server.agents.interaction_agent.agent import _render_active_agents

    monkeypatch.setattr(get_settings(), "routing_design", "D0")
    roster = get_agent_roster()
    roster.clear()
    try:
        roster.add_agent('Quotes & "Renewals"')
        roster.add_agent("Dentist")
        assert _render_active_agents() == (
            '<agent name="Quotes &amp; &quot;Renewals&quot;" />\n<agent name="Dentist" />'
        )
    finally:
        roster.clear()


def test_update_agent_saves_a_changed_record_matched_by_slug(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    roster = _roster(path)
    roster.add_agent("Email to Bob")

    assert roster.update_agent("email to bob!", lambda record: record["emails"].append("bob@example.com")) is True

    assert _records_on_disk(path)[0]["emails"] == ["bob@example.com"]
    assert roster.get_records()[0]["emails"] == ["bob@example.com"]


def test_update_agent_without_a_change_does_not_write(tmp_path: Path) -> None:
    roster = _WriteCounter(tmp_path / "roster.json", log_store=ExecutionAgentLogStore(tmp_path / "logs"))
    roster.add_agent("Dentist")
    writes_before = roster.writes

    assert roster.update_agent("Dentist", lambda record: None) is True
    assert roster.writes == writes_before


def test_update_agent_reports_unknown_agents_and_held_locks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 0.05)
    path = tmp_path / "roster.json"
    roster = _roster(path)
    roster.add_agent("Dentist")
    before = path.read_bytes()

    assert roster.update_agent("Gym", lambda record: record.update(summary="x")) is False
    with _lock_for(path):
        assert roster.update_agent("Dentist", lambda record: record.update(summary="x")) is False
    assert path.read_bytes() == before


def test_add_agents_mints_ids_in_order_skips_existing_slugs_and_writes_once(tmp_path: Path) -> None:
    roster = _WriteCounter(tmp_path / "roster.json", log_store=ExecutionAgentLogStore(tmp_path / "logs"))
    roster.add_agent("Dentist")
    writes_before = roster.writes

    assert roster.add_agents(["Gym", "dentist!", "Landlord", "gym"]) is True

    assert roster.writes == writes_before + 1
    assert [(r["id"], r["name"]) for r in _records_on_disk(tmp_path / "roster.json")] == [
        ("a1", "Dentist"), ("a2", "Gym"), ("a3", "Landlord"),
    ]


def test_add_agents_continues_past_the_highest_id_and_skips_no_op_writes(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    path.write_text(json.dumps({"version": 2, "agents": [
        {"id": "a1", "name": "Dentist"}, {"id": "a5", "name": "Gym"},
    ]}))
    roster = _WriteCounter(path, log_store=ExecutionAgentLogStore(tmp_path / "logs"))

    assert roster.add_agents(["dentist!", "gym"]) is True
    assert roster.add_agents([]) is True
    assert roster.writes == 0

    roster.add_agents(["Landlord"])
    assert [r["id"] for r in _records_on_disk(path)] == ["a1", "a5", "a6"]


def test_set_records_replaces_the_registry_in_one_write(tmp_path: Path) -> None:
    roster = _WriteCounter(tmp_path / "roster.json", log_store=ExecutionAgentLogStore(tmp_path / "logs"))
    roster.add_agents(["Dentist", "Gym"])
    records = roster.get_records()
    records[1]["summary"] = "Weekly gym schedule"
    del records[0]["emails"]  # normalized back to the default, as on load
    writes_before = roster.writes

    assert roster.set_records(records) is True

    assert roster.writes == writes_before + 1
    assert _records_on_disk(tmp_path / "roster.json") == roster.get_records()
    assert roster.get_records()[1]["summary"] == "Weekly gym schedule"
    assert roster.get_records()[0]["emails"] == []


@pytest.mark.parametrize(
    "break_it",
    [
        lambda records: records[1].update(id="a1"),
        lambda records: records[1].update(name="dentist!"),  # same slug as records[0]
        lambda records: records[1].pop("name"),
    ],
)
def test_set_records_rejects_duplicates_and_invalid_records_without_writing(tmp_path: Path, break_it) -> None:
    path = tmp_path / "roster.json"
    roster = _roster(path)
    roster.add_agents(["Dentist", "Gym"])
    before, memory = path.read_bytes(), roster.get_records()
    records = roster.get_records()
    break_it(records)

    assert roster.set_records(records) is False
    assert path.read_bytes() == before and roster.get_records() == memory


def test_bulk_writes_under_a_held_lock_change_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 0.05)
    path = tmp_path / "roster.json"
    roster = _roster(path)
    roster.add_agent("Dentist")
    before, memory = path.read_bytes(), roster.get_records()

    with _lock_for(path):
        assert roster.add_agents(["Gym"]) is False
        assert roster.set_records([]) is False
    assert path.read_bytes() == before and roster.get_records() == memory
