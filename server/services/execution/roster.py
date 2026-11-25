"""Simple agent roster management - just a list of agent names."""

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Callable

from filelock import FileLock, Timeout

from ...logging_config import logger
from ...paths import get_data_dir

# Upstream retried a non-blocking lock for ~1.5 s (0.1 + 0.2 + 0.4 + 0.8) before giving up.
_LOCK_TIMEOUT_SECONDS = 1.5
# On Windows os.replace fails while any other handle has roster.json open
# (e.g. antivirus or an indexer), so the swap is retried briefly (~0.2 s).
_REPLACE_RETRY_DELAYS = (0.01, 0.02, 0.05, 0.1)


class AgentRoster:
    """Simple roster that stores agent names in a JSON file."""

    def __init__(self, roster_path: Path):
        self._roster_path = roster_path
        self._lock_path = roster_path.with_name(roster_path.name + ".lock")
        self._agents: list[str] = []
        self.load()

    def load(self) -> None:
        """Load agent names from roster.json, creating it if missing.

        Runs under the same lock as writes, so our own reads never hold the file
        open while a write swaps it in (which fails on Windows). If the lock
        cannot be taken, the roster already in memory is kept rather than emptied.
        """
        try:
            self._roster_path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock():
                if self._roster_path.exists():
                    data = self._read_json()
                    if isinstance(data, list):
                        self._agents = [str(name) for name in data]
                else:
                    self._agents = []
                    self._write_atomic(json.dumps(self._agents, indent=2))
        except Timeout:
            logger.warning("Failed to acquire lock on roster.json; keeping roster in memory")
        except Exception as exc:
            logger.warning(f"Failed to load roster.json: {exc}")
            self._agents = []

    def save(self) -> None:
        """Save the in-memory agent names to roster.json, replacing what is on disk.

        Same semantics as upstream; additions go through add_agent, which merges
        with the file instead of overwriting it.
        """
        agents = list(self._agents)
        self._update(lambda _on_disk: agents)

    def add_agent(self, agent_name: str) -> None:
        """Add an agent to the roster if not already present."""
        if agent_name not in self._agents:
            self._update(lambda on_disk: on_disk if agent_name in on_disk else on_disk + [agent_name])

    def get_agents(self) -> list[str]:
        """Get list of all agent names."""
        return list(self._agents)

    def clear(self) -> None:
        """Clear the agent roster."""
        try:
            with self._lock():
                if self._roster_path.exists():
                    self._roster_path.unlink()
                self._agents = []
            logger.info("Cleared agent roster")
        except Exception as exc:
            logger.warning(f"Failed to clear roster.json: {exc}")

    def _update(self, change: Callable[[list[str]], list[str]]) -> None:
        """Apply change to the roster on disk under the lock, then adopt the result.

        Read-modify-write happens inside one lock hold, so concurrent writers
        (threads or processes) never overwrite each other's additions. Memory is
        updated only after the write succeeds, and still under the lock so that
        updates land in memory in the same order as on disk; on failure both the
        file and memory are left untouched.
        """
        try:
            self._roster_path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock():
                agents = change(self._read_agents_for_update())
                self._write_atomic(json.dumps(agents, indent=2))
                self._agents = agents
        except Timeout:
            logger.warning("Failed to acquire lock on roster.json; existing file left unchanged")
        except Exception as exc:
            logger.warning(f"Failed to save roster.json: {exc}")

    def _lock(self) -> FileLock:
        """Lock on a sidecar file, so waiting for it never touches roster.json."""
        return FileLock(str(self._lock_path), timeout=_LOCK_TIMEOUT_SECONDS)

    def _read_json(self) -> object:
        """Parse roster.json. Caller holds the lock."""
        with open(self._roster_path, 'r') as f:
            return json.load(f)

    def _read_agents_for_update(self) -> list[str]:
        """Current names on disk for an update. Caller holds the lock.

        A missing, unparseable or non-list file counts as empty, as upstream's
        load() treated it before the next save overwrote it. Read errors propagate
        so the update is abandoned instead of writing a truncated roster.
        """
        if not self._roster_path.exists():
            return []
        try:
            data = self._read_json()
        except ValueError as exc:
            logger.warning(f"Ignoring unparseable roster.json: {exc}")
            return []
        return [str(name) for name in data] if isinstance(data, list) else []

    def _write_atomic(self, content: str) -> None:
        """Write content to a temp file next to roster.json, then replace it."""
        fd, temp_name = tempfile.mkstemp(
            dir=str(self._roster_path.parent), prefix=".roster-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())  # content is on disk before the swap makes it visible
            _replace_with_retry(temp_name, self._roster_path)
        except BaseException:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise


def _replace_with_retry(source: str, target: Path) -> None:
    """os.replace, retried on PermissionError (see _REPLACE_RETRY_DELAYS)."""
    for delay in _REPLACE_RETRY_DELAYS:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(delay)
    os.replace(source, target)


_DATA_DIR = get_data_dir()
_ROSTER_PATH = _DATA_DIR / "execution_agents" / "roster.json"

_agent_roster = AgentRoster(_ROSTER_PATH)


def get_agent_roster() -> AgentRoster:
    """Get the singleton roster instance."""
    return _agent_roster
