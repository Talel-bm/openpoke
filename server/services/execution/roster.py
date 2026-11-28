"""Agent registry: one record per execution agent, stored in roster.json (version 2).

Version 1 (upstream) was a JSON list of names; it is migrated in place on load.
Agents are unique by slug, the same key the log store uses for log file names,
so two names that share a slug are one agent with one memory.
"""

import copy
import json
import os
import shutil
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from filelock import FileLock, Timeout

from ...config import get_settings
from ...logging_config import logger
from ...paths import get_data_dir
from ...utils.timezones import now_in_user_timezone
# _slugify is imported, not copied: the registry key must always equal the log file name.
from .cards import card_fields
from .log_store import ExecutionAgentLogStore, _slugify, get_execution_agent_logs

# Upstream retried a non-blocking lock for ~1.5 s (0.1 + 0.2 + 0.4 + 0.8) before giving up.
_LOCK_TIMEOUT_SECONDS = 1.5
# On Windows os.replace fails while any other handle has roster.json open
# (e.g. antivirus or an indexer), so the swap is retried briefly (~0.2 s).
_REPLACE_RETRY_DELAYS = (0.01, 0.02, 0.05, 0.1)

_VERSION = 2
# Same format as execution log timestamps, so migrated records can copy them and
# all registry timestamps sort as strings.
_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"

AgentRecord = Dict[str, Any]


class UnsupportedRosterError(Exception):
    """roster.json parses but is not a format this code can read (e.g. a newer version)."""


class AgentRoster:
    """Registry of execution agents, persisted as roster.json (version 2)."""

    def __init__(self, roster_path: Path, log_store: Optional[ExecutionAgentLogStore] = None):
        self._roster_path = roster_path
        self._lock_path = roster_path.with_name(roster_path.name + ".lock")
        self._log_store = log_store if log_store is not None else get_execution_agent_logs()
        self._agents: List[AgentRecord] = []
        self.load()

    def load(self) -> None:
        """Load the registry from roster.json, creating it if missing.

        A version 1 file is migrated and written back as version 2 within the same
        lock hold. Runs under the same lock as writes, so our own reads never hold
        the file open while a write swaps it in (which fails on Windows). If the
        lock cannot be taken, the roster already in memory is kept rather than emptied.
        """
        try:
            self._roster_path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock():
                if self._roster_path.exists():
                    records, migrated = self._parse(self._read_json())
                    if migrated:
                        self._save_migration(records)
                    self._agents = records
                else:
                    self._agents = []
                    self._write_records(self._agents)
        except Timeout:
            logger.warning("Failed to acquire lock on roster.json; keeping roster in memory")
        except Exception as exc:
            logger.warning(f"Failed to load roster.json: {exc}")
            self._agents = []

    def save(self) -> None:
        """Save the in-memory registry to roster.json, replacing what is on disk.

        Same semantics as upstream; additions go through add_agent, which merges
        with the file instead of overwriting it.
        """
        records = copy.deepcopy(self._agents)
        self._update(lambda _on_disk: records)

    def add_agent(self, agent_name: str) -> Optional[AgentRecord]:
        """Add an agent unless one with the same slug exists.

        Checks the file, not memory, which another instance may have made stale.
        Returns the new or existing record, or None if the roster could not be updated.
        """
        slug = _slugify(agent_name)
        result: List[AgentRecord] = []

        def _add(on_disk: List[AgentRecord]) -> List[AgentRecord]:
            existing = _find_by_slug(on_disk, slug)
            if existing is not None:
                result.append(existing)
                return on_disk
            record = _new_record(_next_id(on_disk), agent_name, _now())
            result.append(record)
            return on_disk + [record]

        if not self._update(_add):
            return None
        return copy.deepcopy(result[0])

    def add_agents(self, agent_names: List[str]) -> bool:
        """Add several agents in one write, as add_agent would one by one (ids in order, existing slugs skipped).

        For bulk imports such as eval fixtures, where one write per agent would
        rewrite a growing file thousands of times.
        """

        def _add(on_disk: List[AgentRecord]) -> List[AgentRecord]:
            records = list(on_disk)
            slugs = {record["slug"] for record in records}
            number = int(_next_id(records)[1:])  # counted up here: _next_id per agent would be quadratic
            for name in agent_names:
                if _slugify(name) not in slugs:
                    slugs.add(_slugify(name))
                    records.append(_new_record(f"a{number}", name, _now()))
                    number += 1
            return records if len(records) > len(on_disk) else on_disk  # nothing added: no write

        return self._update(_add)

    def set_records(self, records: List[AgentRecord]) -> bool:
        """Replace the registry with these records in one write (bulk imports such as eval fixtures).

        Like save(), this replaces rather than merges. Records are normalized as on
        load. Returns False, writing nothing, if a record is invalid or two records
        share an id or a slug.
        """

        def _replace(_on_disk: List[AgentRecord]) -> List[AgentRecord]:
            normalized = [_normalize_record(copy.deepcopy(record)) for record in records]
            for field in ("id", "slug"):
                if len({record[field] for record in normalized}) != len(normalized):
                    raise ValueError(f"two records share a {field}")
            return normalized

        return self._update(_replace)

    def update_agent(self, agent_name: str, change: Callable[[AgentRecord], None]) -> bool:
        """Apply change to a copy of the agent's record (matched by slug on disk); save it if it changed.

        Returns False when no agent has that slug or the roster could not be updated.
        """
        slug = _slugify(agent_name)
        found: List[bool] = []

        def _apply(on_disk: List[AgentRecord]) -> List[AgentRecord]:
            index = next((i for i, record in enumerate(on_disk) if record["slug"] == slug), None)
            if index is None:
                return on_disk
            found.append(True)
            updated = copy.deepcopy(on_disk[index])
            change(updated)
            if updated == on_disk[index]:
                return on_disk
            return on_disk[:index] + [updated] + on_disk[index + 1:]

        return self._update(_apply) and bool(found)

    def refresh_card(self, agent_name: str) -> bool:
        """Rebuild the agent's card fields from its log (after each run).

        The log is read before the roster lock is taken, so a long log never makes
        other writers wait. Names with the same slug share the log file. If two runs
        of one agent overlap, the later write may carry the earlier read; the next
        refresh corrects it. Never raises: the caller must always finish its batch.
        """
        try:
            identities = _user_identities()
            entries = list(self._log_store.iter_entries(agent_name))
        except Exception as exc:
            logger.warning(f"Failed to read the log for agent '{agent_name}': {exc}")
            return False
        # An agent that has just run is active again, even if it was archived.
        return self.update_agent(
            agent_name, lambda record: record.update(card_fields(entries, record, identities), status="active")
        )

    def archive_inactive(self, days: int) -> List[str]:
        """Archive active agents idle for more than days that have no open drafts or reminders.

        An open draft or reminder is work the user may still refer to ("send it"), so
        its agent stays in the view. Archiving changes only the status: keys and open
        items stay, so the resolver and the Gmail guards see the agent as before.
        Returns the archived names; days <= 0 archives nothing. Never raises.
        """
        if days <= 0:
            return []
        try:
            cutoff = (datetime.strptime(_now(), _TIMESTAMP_FORMAT) - timedelta(days=days)).strftime(_TIMESTAMP_FORMAT)
        except (ValueError, OverflowError) as exc:  # e.g. ARCHIVE_AFTER_DAYS set to millions
            logger.warning(f"Archiving skipped: {exc}")
            return []
        archived: List[str] = []

        def _archive(on_disk: List[AgentRecord]) -> List[AgentRecord]:
            records = []
            for record in on_disk:
                # Registry timestamps share one fixed format, so they compare as strings.
                # No timestamp: activity unknown, kept.
                idle = "" < record["last_active_at"] < cutoff
                if record["status"] == "active" and idle and not any(record["open"].values()):
                    record = dict(record, status="archived")
                    archived.append(record["name"])
                records.append(record)
            return records if archived else on_disk  # nothing archived: no write

        if not self._update(_archive):
            return []
        return archived

    def find_agent(self, agent_name: str) -> Optional[AgentRecord]:
        """Return the record whose slug matches agent_name's, if any."""
        record = _find_by_slug(self._agents, _slugify(agent_name))
        return copy.deepcopy(record) if record is not None else None

    def find_agent_by_id(self, agent_id: str) -> Optional[AgentRecord]:
        """Return the record with this id, if any."""
        for record in self._agents:
            if record["id"] == agent_id:
                return copy.deepcopy(record)
        return None

    def get_agents(self) -> list[str]:
        """Get list of all agent names."""
        return [record["name"] for record in self._agents]

    def get_records(self) -> List[AgentRecord]:
        """Get copies of all agent records, in roster order."""
        return copy.deepcopy(self._agents)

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

    def _update(self, change: Callable[[List[AgentRecord]], List[AgentRecord]]) -> bool:
        """Apply change to the registry on disk under the lock, then adopt the result.

        Read-modify-write happens inside one lock hold, so concurrent writers
        (threads or processes) never overwrite each other's additions. Memory is
        updated only after the write succeeds, and still under the lock so that
        updates land in memory in the same order as on disk; on failure both the
        file and memory are left untouched. Returns whether the update happened.
        """
        try:
            self._roster_path.parent.mkdir(parents=True, exist_ok=True)
            with self._lock():
                on_disk, migrated = self._read_records_for_update()
                records = change(on_disk)
                if records is not on_disk or migrated:
                    self._write_records(records)
                self._agents = records
            return True
        except Timeout:
            logger.warning("Failed to acquire lock on roster.json; existing file left unchanged")
        except Exception as exc:
            logger.warning(f"Failed to save roster.json: {exc}")
        return False

    def _lock(self) -> FileLock:
        """Lock on a sidecar file, so waiting for it never touches roster.json."""
        return FileLock(str(self._lock_path), timeout=_LOCK_TIMEOUT_SECONDS)

    def _read_json(self) -> object:
        """Parse roster.json. Caller holds the lock."""
        with open(self._roster_path, 'r', encoding="utf-8") as f:
            return json.load(f)

    def _read_records_for_update(self) -> Tuple[List[AgentRecord], bool]:
        """Current records on disk for an update, and whether they were migrated. Caller holds the lock.

        A missing file counts as empty. An unparseable file is copied aside and
        counts as empty, as upstream's load() treated it before the next save
        overwrote it. Read errors and unsupported formats propagate so the update
        is abandoned instead of overwriting data this code cannot read.
        """
        if not self._roster_path.exists():
            return [], False
        try:
            data = self._read_json()
        except ValueError as exc:
            self._back_up_unparseable(exc)
            return [], False
        return self._parse(data)

    def _parse(self, data: object) -> Tuple[List[AgentRecord], bool]:
        """Records from parsed roster.json, and whether they were migrated from version 1."""
        if isinstance(data, list):
            return self._migrate_v1(data), True
        if isinstance(data, dict) and data.get("version") == _VERSION and isinstance(data.get("agents"), list):
            return [_normalize_record(raw) for raw in data["agents"]], False
        raise UnsupportedRosterError("roster.json is not a version 1 or version 2 roster")

    def _migrate_v1(self, names: list) -> List[AgentRecord]:
        """Version 1 names to records. Ids follow list order, so every process mints the same ids.

        Reads each agent's log under the roster lock; this happens once per v1 file.
        """
        records: List[AgentRecord] = []
        for name in (str(item) for item in names):
            if _find_by_slug(records, _slugify(name)) is not None:
                logger.info(f"Merged agent '{name}' into an existing agent with the same slug")
                continue
            records.append(self._record_from_log(f"a{len(records) + 1}", name))
        logger.info(f"Migrated roster.json to version {_VERSION} ({len(records)} agents)")
        return records

    def _record_from_log(self, agent_id: str, name: str) -> AgentRecord:
        """New record whose card (summary, timestamps, counts, people) comes from the agent's log, if any."""
        entries = list(self._log_store.iter_entries(name))
        created_at = next((timestamp for _tag, timestamp, _payload in entries if timestamp), _now())
        record = _new_record(agent_id, name, created_at)
        record.update(card_fields(entries, record, _user_identities()))
        return record

    def _save_migration(self, records: List[AgentRecord]) -> None:
        """Write migrated records. Caller holds the lock.

        A failed write keeps the migration in memory only; ids are deterministic,
        so the next successful migration mints the same ones.
        """
        try:
            self._write_records(records)
        except OSError as exc:
            logger.warning(f"Failed to save migrated roster.json; will retry on next load: {exc}")

    def _back_up_unparseable(self, exc: ValueError) -> None:
        """Copy an unparseable roster.json aside before it is overwritten. Caller holds the lock."""
        stem = f"{self._roster_path.name}.corrupt-{now_in_user_timezone('%Y%m%d-%H%M%S')}"
        backup = self._roster_path.with_name(stem)
        suffix = 1
        while backup.exists():  # never overwrite an earlier backup
            suffix += 1
            backup = self._roster_path.with_name(f"{stem}-{suffix}")
        shutil.copyfile(self._roster_path, backup)
        logger.warning(f"Unparseable roster.json ({exc}) copied to {backup.name}; starting a new roster")

    def _write_records(self, records: List[AgentRecord]) -> None:
        """Write records as a version 2 roster. Caller holds the lock."""
        self._write_atomic(json.dumps({"version": _VERSION, "agents": records}, indent=2))

    def _write_atomic(self, content: str) -> None:
        """Write content to a temp file next to roster.json, then replace it."""
        fd, temp_name = tempfile.mkstemp(
            dir=str(self._roster_path.parent), prefix=".roster-", suffix=".tmp"
        )
        try:
            # Fixed encoding and newlines so the file is byte-identical on every platform.
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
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


def _now() -> str:
    """Current time in the user's timezone, in the registry's timestamp format."""
    return now_in_user_timezone(_TIMESTAMP_FORMAT)


def _user_identities() -> List[str]:
    """The user's own addresses and names, never recorded as an agent's people or emails."""
    return get_settings().user_identities


def _new_record(agent_id: str, name: str, created_at: str) -> AgentRecord:
    """A fresh record with every version 2 field at its default."""
    return {
        "id": agent_id,
        "name": name,
        "slug": _slugify(name),
        "created_at": created_at,
        "last_active_at": created_at,
        "request_count": 0,
        "status": "active",
        "summary": "",
        "people": [],
        "emails": [],
        "keys": {"thread_ids": [], "message_ids": [], "draft_ids": [], "trigger_ids": []},
        "open": {"drafts": [], "triggers": []},
    }


def _normalize_record(raw: object) -> AgentRecord:
    """A stored record with missing or wrong-typed fields set to their defaults.

    Later code can rely on each field's type; elements inside lists are not
    checked. Unknown fields are kept. The slug is always recomputed from the name,
    and a missing created_at or last_active_at becomes "".
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not isinstance(raw.get("name"), str):
        raise UnsupportedRosterError(f"invalid agent record in roster.json: {raw!r}")
    defaults = _new_record(raw["id"], raw["name"], "")
    record = _typed_fields(raw, defaults)
    for field in ("keys", "open"):
        record[field] = _typed_fields(record[field], defaults[field])
    record["slug"] = defaults["slug"]
    return record


def _typed_fields(stored: dict, defaults: dict) -> dict:
    """Each default replaced by the stored value when its type is exactly the same
    (so a bool does not pass for an int), followed by stored fields not in defaults."""
    typed = {
        key: stored[key] if type(stored.get(key)) is type(default) else default
        for key, default in defaults.items()
    }
    typed.update((key, value) for key, value in stored.items() if key not in defaults)
    return typed


def _find_by_slug(records: List[AgentRecord], slug: str) -> Optional[AgentRecord]:
    for record in records:
        if record["slug"] == slug:
            return record
    return None


def _next_id(records: List[AgentRecord]) -> str:
    """One past the highest id. Records are only removed by clear(), so ids are not reused while the roster exists."""
    numbers = [
        int(r["id"][1:]) for r in records if r["id"][:1] == "a" and r["id"][1:].isascii() and r["id"][1:].isdigit()
    ]
    return f"a{max(numbers, default=0) + 1}"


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
