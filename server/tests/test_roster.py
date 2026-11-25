"""Tests for roster persistence: atomic, lock-safe, Windows-compatible saves.

Registry v2 (migration, slug uniqueness, ids) is tested in test_registry.py.
"""

from __future__ import annotations

import importlib
import json
import threading
from pathlib import Path

import pytest
from filelock import FileLock, Timeout

from server.services.execution import roster as roster_module
from server.services.execution.roster import AgentRoster


def _lock_for(path: Path) -> FileLock:
    return FileLock(str(path.with_name(path.name + ".lock")))


def _temp_files(directory: Path) -> list[str]:
    # The .lock file is left in place on Linux and removed on Windows; only temp files matter.
    return [p.name for p in directory.iterdir() if p.suffix == ".tmp"]


def _names_on_disk(path: Path) -> list[str]:
    return [record["name"] for record in json.loads(path.read_text())["agents"]]


def test_server_imports_on_this_platform() -> None:
    # Upstream imported fcntl, so the server could not start on Windows.
    importlib.import_module("server.server")


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "execution_agents" / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Renewal - Alice Chen")
    roster.add_agent("Dentist appointment")

    assert _names_on_disk(path) == ["Renewal - Alice Chen", "Dentist appointment"]
    assert AgentRoster(path).get_agents() == ["Renewal - Alice Chen", "Dentist appointment"]


def test_held_lock_never_empties_roster(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Upstream opened roster.json with 'w' (truncating it) before trying the lock.
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 0.05)
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")
    before = path.read_bytes()

    with _lock_for(path):
        roster.add_agent("New agent")

    assert path.read_bytes() == before
    assert roster.get_agents() == ["Existing agent"]  # memory not ahead of disk


def test_failed_replace_keeps_old_file_and_no_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")
    before = path.read_bytes()

    def _fail(*_args: object) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr(roster_module.os, "replace", _fail)
    roster.add_agent("New agent")

    assert path.read_bytes() == before
    assert roster.get_agents() == ["Existing agent"]  # memory not ahead of disk
    assert _temp_files(tmp_path) == []


def test_saves_leave_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    for index in range(5):
        roster.add_agent(f"agent {index}")

    assert _temp_files(tmp_path) == []


def test_missing_file_loads_empty(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "roster.json"
    assert AgentRoster(path).get_agents() == []
    assert json.loads(path.read_text()) == {"version": 2, "agents": []}


def test_save_succeeds_while_another_handle_has_file_open(tmp_path: Path) -> None:
    # On Windows os.replace fails while any handle is open on the target; the
    # save must retry instead of silently dropping the update. (On Linux the
    # replace never fails, so this only exercises the retry on Windows.)
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")
    opened = threading.Event()

    def _hold_open() -> None:
        with open(path):
            opened.set()
            threading.Event().wait(0.05)

    reader = threading.Thread(target=_hold_open)
    reader.start()
    opened.wait()
    roster.add_agent("New agent")
    reader.join()

    assert _names_on_disk(path) == ["Existing agent", "New agent"]


def test_load_under_held_lock_keeps_roster_in_memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 0.05)
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")
    path.write_text(json.dumps(["Changed on disk"]))

    with _lock_for(path):
        roster.load()

    assert roster.get_agents() == ["Existing agent"]


def test_corrupt_file_loads_empty_without_raising(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    path.write_text("{not json")
    assert AgentRoster(path).get_agents() == []


def _run_threads(roster: AgentRoster, batches: list[list[str]], *, load_between: bool) -> None:
    def _add_all(batch: list[str]) -> None:
        for name in batch:
            roster.add_agent(name)
            if load_between:
                roster.load()

    workers = [threading.Thread(target=_add_all, args=(batch,)) for batch in batches]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()


@pytest.mark.parametrize("load_between", [False, True])
def test_threads_sharing_one_roster_lose_no_additions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, load_between: bool
) -> None:
    # Generous timeout: this test is about lost additions, not lock contention on slow machines.
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 30)
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    batches = [[f"t{thread} agent {index}" for index in range(40)] for thread in range(4)]

    _run_threads(roster, batches, load_between=load_between)

    expected = sorted(name for batch in batches for name in batch)
    assert sorted(_names_on_disk(path)) == expected
    # Without load_between, memory is only ever set by writes: it must end in step with disk.
    assert sorted(roster.get_agents()) == expected


def test_separate_instances_keep_each_others_additions(tmp_path: Path) -> None:
    # Two processes each hold their own roster; an add must not overwrite the other's.
    path = tmp_path / "roster.json"
    first, second = AgentRoster(path), AgentRoster(path)
    first.add_agent("From first")
    second.add_agent("From second")

    assert _names_on_disk(path) == ["From first", "From second"]


def test_clear_removes_file_and_memory(tmp_path: Path) -> None:
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")

    roster.clear()

    assert roster.get_agents() == []
    assert not path.exists()


def test_clear_under_held_lock_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roster_module, "_LOCK_TIMEOUT_SECONDS", 0.05)
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")

    with _lock_for(path):
        roster.clear()

    assert roster.get_agents() == ["Existing agent"]
    assert _names_on_disk(path) == ["Existing agent"]


def test_replace_retried_on_permission_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    real_replace = roster_module.os.replace
    failures = iter([True, True])

    def _flaky_replace(source: str, target: Path) -> None:
        if next(failures, False):
            raise PermissionError("simulated: file open elsewhere")
        real_replace(source, target)

    monkeypatch.setattr(roster_module.os, "replace", _flaky_replace)
    roster.add_agent("New agent")

    assert _names_on_disk(path) == ["New agent"]
    assert roster.get_agents() == ["New agent"]


def test_replace_gives_up_after_retries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "roster.json"
    roster = AgentRoster(path)
    roster.add_agent("Existing agent")
    before = path.read_bytes()

    def _always_denied(*_args: object) -> None:
        raise PermissionError("simulated: file open elsewhere")

    monkeypatch.setattr(roster_module.os, "replace", _always_denied)
    roster.add_agent("New agent")

    assert path.read_bytes() == before
    assert roster.get_agents() == ["Existing agent"]
    assert _temp_files(tmp_path) == []


class _LockCheckingRoster(AgentRoster):
    """Fails if memory is set by a write without the file lock held."""

    checking = False

    @property
    def _agents(self) -> list[str]:
        return self.__dict__["_agents"]

    @_agents.setter
    def _agents(self, value: list[str]) -> None:
        if self.checking:
            probe = FileLock(str(self._lock_path), timeout=0)
            try:
                probe.acquire()
            except Timeout:
                pass  # held by the writer, as required
            else:
                probe.release()
                raise AssertionError("memory updated without holding the roster lock")
        self.__dict__["_agents"] = value


def test_memory_is_updated_under_the_lock(tmp_path: Path) -> None:
    # Setting memory after releasing the lock lets concurrent writers adopt
    # results out of order (memory behind disk); this checks it deterministically.
    roster = _LockCheckingRoster(tmp_path / "roster.json")
    roster.checking = True

    roster.add_agent("New agent")
    roster.clear()

    assert roster.get_agents() == []
