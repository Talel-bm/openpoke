"""Eval world: install target agents, filler agents and a conversation history (SPEC 9.2).

Everything is written through the production writers (the agent log store, the
execution agent's tool recording with its ownership hook, the roster, the
conversation log) under a fixed clock, so the same world, size and seed always
give the same files. Rosters are nested: the first n agents are the same at
every size >= n.

Importing this module imports `server`, which binds the data dir and reads
USER_IDENTITIES at import time. Entry points set both first (reading the
identities from world.json as plain JSON), then import this module.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import random
import re
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple

from server.agents.execution_agent.agent import ExecutionAgent
from server.config import get_settings
from server import paths
from server.paths import get_data_dir
from server.services.conversation import get_conversation_log
from server.services.conversation import log as conversation_log_module
from server.services.execution import get_agent_roster, get_execution_agent_logs
from server.services.execution import log_store as log_store_module
from server.services.execution import roster as roster_module
from server.services.execution.log_store import _slugify
from server.services.execution.cards import card_fields

World = Dict[str, Any]
Filler = Dict[str, Any]

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
_STEP_KINDS = ("request", "tool", "response")
_HISTORY_KINDS = ("user", "reply", "agent")
# Conversation entries a case adds on top of its history: the user's message and one reply.
_CASE_ENTRIES = 2
# Modules whose writers read the clock while installing (ownership reads it through
# roster._now; the working-memory log is given the conversation log's timestamp).
_CLOCK_MODULES = (log_store_module, roster_module, conversation_log_module)
# Folders install() writes; fingerprint() hashes only these.
_WRITTEN_DIRS = ("execution_agents", "conversation")

# Filler names are "<when> <topic> <thing>": hobby and household words, no people, no addresses.
_FILLER_WHEN = ("Weekly", "Monthly", "Spring", "Summer", "Autumn", "Winter", "Morning", "Weekend")
_FILLER_TOPICS = (
    "Sourdough", "Houseplant", "Bicycle", "Aquarium", "Balcony", "Pantry", "Garage", "Compost",
    "Watercolour", "Chess", "Hiking", "Pottery", "Birdwatching", "Recycling", "Laundry", "Kayak",
    "Telescope", "Origami", "Woodworking", "Knitting", "Podcast", "Bonsai", "Terrarium", "Jigsaw",
    "Crossword", "Kombucha", "Herb", "Vinyl", "Cycling", "Baking", "Camping", "Fishing",
    "Photography", "Calligraphy", "Beekeeping", "Mushroom", "Seedling", "Firewood", "Snowshoe", "Lantern",
)
_FILLER_THINGS = (
    "Log", "Schedule", "Inventory", "Checklist", "Notes", "Budget", "Playlist", "Supplies", "Logbook",
    "Wishlist", "Routine", "Tracker", "Planner", "Catalogue", "Reminders", "Map", "Journal", "Rota",
    "Archive", "Roundup",
)
_FILLER_REQUESTS = (
    "Keep the {topic} {thing} up to date and flag anything that needs doing.",
    "Start a {topic} {thing} and remind me of anything due this week.",
    "Tidy up the {topic} {thing} and list what is left.",
)
_FILLER_RESPONSE = "Done: the {topic} {thing} is up to date. Nothing needs your attention."


def load_world(path: Path) -> World:
    """Read a world file and check it; raises ValueError naming the first problem."""
    world = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # tolerates a BOM (Windows editors)
    try:
        start, now = parse_time(world["start"]), parse_time(world["now"])
        if start >= now:
            raise ValueError("start must be before now")
        slugs = [_slugify(agent["name"]) for agent in world["agents"]]
        if len(set(slugs)) != len(slugs):
            raise ValueError("two target names share a slug (they would be one agent)")
        for index, agent in enumerate(world["agents"], start=1):
            if agent["id"] != f"a{index}":
                raise ValueError(f"agent {agent['name']!r} must have id a{index}: ids follow list order")
            if not agent["steps"]:
                raise ValueError(f"agent {agent['id']} has no steps")
            _check_entries(f"agent {agent['id']}", agent["steps"], _STEP_KINDS, start, now)
        limit = _summarization_limit()
        targets = {agent["id"]: agent for agent in world["agents"]}
        for name, variant in world["histories"].items():
            if not isinstance(variant, dict) or not isinstance(variant.get("agent_steps", {}), dict):
                raise ValueError(f"history {name!r} must be an object: conversation (a list) and optional agent_steps")
            conversation = variant["conversation"]
            _check_entries(f"history {name!r}", conversation, _HISTORY_KINDS, start, now)
            if limit is not None and len(conversation) + _CASE_ENTRIES >= limit:
                raise ValueError(f"history {name!r} is too long: a case on it would start the summarizer (an LLM call)")
            for agent_id, steps in variant.get("agent_steps", {}).items():
                if agent_id not in targets:
                    raise ValueError(f"history {name!r} adds steps to unknown agent {agent_id}")
                after = parse_time(targets[agent_id]["steps"][-1]["at"])  # added steps follow the agent's own
                _check_entries(f"history {name!r}, agent {agent_id}", steps, _STEP_KINDS, after, now)
        if not isinstance(world["user"]["identities"], list):
            raise ValueError("user.identities must be a list")
    except KeyError as exc:
        raise ValueError(f"world file is missing field {exc}") from None
    return world


def install(world: World, size: int, history: str, seed: int = 0) -> None:
    """Replace the agents and the conversation in the data dir with the world at this roster size.

    The history variant sets the conversation and may add steps to target agents
    (a second open draft, a thread with another underwriter), so cases can differ
    in world state without separate worlds.
    """
    _check_environment(world)
    targets = world["agents"]
    if size < len(targets):
        raise ValueError(f"size {size} is smaller than the {len(targets)} target agents")
    if history not in world["histories"]:
        raise ValueError(f"unknown history {history!r}")
    now = parse_time(world["now"])
    fillers = filler_agents(size - len(targets), seed, parse_time(world["start"]), now)
    _check_fillers_share_no_word_with_targets(fillers, targets)

    get_agent_roster().clear()
    get_execution_agent_logs().clear_all()
    get_conversation_log().clear()  # also clears the working-memory log
    variant = world["histories"][history]
    added_steps = variant.get("agent_steps", {})
    with frozen_clock(now) as clock:
        for agent in targets:
            _install_target(agent, added_steps.get(agent["id"], []), clock)
        _install_fillers(fillers, clock)
        _install_history(variant["conversation"], clock)


def filler_agents(count: int, seed: int, start: datetime, end: datetime) -> List[Filler]:
    """The first `count` filler agents for this seed; a larger count only adds to the end."""
    combos = list(itertools.product(_FILLER_WHEN, _FILLER_TOPICS, _FILLER_THINGS))
    if count > len(combos):
        raise ValueError(f"at most {len(combos)} fillers can be generated, not {count}")
    rng = random.Random(seed)
    rng.shuffle(combos)  # the whole list, then fillers are drawn in order: every count takes a prefix
    span = max(int((end - start).total_seconds()) - 60, 1)  # leaves a minute for the response
    fillers: List[Filler] = []
    for when, topic, thing in combos[:count]:
        words = {"topic": topic.lower(), "thing": thing.lower()}
        fillers.append({
            "name": f"{when} {topic} {thing}",
            "at": start + timedelta(seconds=rng.randrange(span)),
            "request": rng.choice(_FILLER_REQUESTS).format(**words),
            "response": _FILLER_RESPONSE.format(**words),
        })
    return fillers


def fingerprint() -> str:
    """sha256 over the paths and contents of every file install() writes, the same on every platform.

    Lock files are skipped (filelock keeps them on Linux and removes them on
    Windows), and CRLF counts as LF (the log writers use text mode, so Windows
    writes CRLF).
    """
    digest = hashlib.sha256()
    data_dir = get_data_dir()
    for folder in _WRITTEN_DIRS:
        files = [p for p in (data_dir / folder).rglob("*") if p.is_file() and p.suffix != ".lock"]
        for path in sorted(files, key=lambda p: p.as_posix()):
            digest.update(path.relative_to(data_dir).as_posix().encode("utf-8") + b"\0")
            digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def parse_time(text: str) -> datetime:
    """A world timestamp ("2026-11-20 09:00:00", the log format) as a naive datetime."""
    return datetime.strptime(text, TIMESTAMP_FORMAT)


class _Clock:
    """Stands in for now_in_user_timezone: returns `now`, formatted the same way."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self, fmt: Optional[str] = None, *, default: str = "UTC") -> Any:
        return self.now if fmt is None else self.now.strftime(fmt)


@contextmanager
def frozen_clock(now: datetime) -> Iterator[_Clock]:
    """Every writer reads the returned clock until the block ends; set clock.now before each write."""
    clock = _Clock(now)
    originals = [(module, module.now_in_user_timezone) for module in _CLOCK_MODULES]
    try:
        for module, _original in originals:
            module.now_in_user_timezone = clock
        yield clock
    finally:
        for module, original in originals:
            module.now_in_user_timezone = original


def _install_target(agent: Dict[str, Any], added_steps: List[Dict[str, Any]], clock: _Clock) -> None:
    """Create the agent and replay its steps, then the variant's added ones, as live runs would have written them."""
    name = agent["name"]
    clock.now = parse_time(agent["steps"][0]["at"])
    record = get_agent_roster().add_agent(name)
    if record is None or record["id"] != agent["id"]:
        minted = record["id"] if record else None
        raise RuntimeError(f"agent {name!r} got id {minted}, not {agent['id']} (shares a slug with another?)")
    logs = get_execution_agent_logs()
    for step in agent["steps"] + added_steps:
        clock.now = parse_time(step["at"])
        if "request" in step:
            logs.record_request(name, step["request"])
        elif "tool" in step:
            # Serialized as the execution agent runtime does (json.dumps with default=str).
            arguments = json.dumps(step.get("args", {}), default=str)
            ExecutionAgent(name).record_tool_execution(step["tool"], arguments, json.dumps(step.get("result"), default=str))
        else:
            logs.record_agent_response(name, step["response"])
    if not get_agent_roster().refresh_card(name):
        raise RuntimeError(f"could not build the card for agent {name!r}")


def _install_fillers(fillers: List[Filler], clock: _Clock) -> None:
    """Log each filler's one request and response, then save all their records in two writes."""
    if not fillers:
        return
    logs = get_execution_agent_logs()
    entries: Dict[str, List[Any]] = {}
    for filler in fillers:
        request_at, response_at = filler["at"], filler["at"] + timedelta(minutes=1)
        clock.now = request_at
        logs.record_request(filler["name"], filler["request"])
        clock.now = response_at
        logs.record_agent_response(filler["name"], filler["response"])
        # The entries just written, kept to skip reading 1,600 files back (slow on Windows).
        entries[filler["name"]] = [
            ("agent_request", request_at.strftime(TIMESTAMP_FORMAT), filler["request"]),
            ("agent_response", response_at.strftime(TIMESTAMP_FORMAT), filler["response"]),
        ]

    roster = get_agent_roster()
    if not roster.add_agents([filler["name"] for filler in fillers]):
        raise RuntimeError("could not add the filler agents")
    identities = get_settings().user_identities
    records = roster.get_records()
    for record in records:
        logged = entries.get(record["name"])
        if logged is None:  # a target
            continue
        record.update(card_fields(logged, record, identities))  # what refresh_card does, without a write each
        record["created_at"] = logged[0][1]  # created when its first request was logged
    if not roster.set_records(records):
        raise RuntimeError("could not save the filler cards")


def _install_history(entries: List[Dict[str, str]], clock: _Clock) -> None:
    """Write the conversation entries through the conversation log, each at its own time."""
    log = get_conversation_log()
    writers = {"user": log.record_user_message, "reply": log.record_reply, "agent": log.record_agent_message}
    for entry in entries:
        kind = next(kind for kind in _HISTORY_KINDS if kind in entry)
        clock.now = parse_time(entry["at"])
        writers[kind](entry[kind])


def _check_entries(label: str, entries: List[Dict[str, Any]], kinds: Tuple[str, ...], start: datetime, now: datetime) -> None:
    """Each entry has exactly one of `kinds` and an `at` within [start, now], in order."""
    previous = start
    for position, entry in enumerate(entries, start=1):
        found = [kind for kind in kinds if kind in entry]
        if len(found) != 1:
            raise ValueError(f"{label}, entry {position}: needs exactly one of {', '.join(kinds)}")
        at = parse_time(entry["at"])
        if not previous <= at <= now:
            raise ValueError(f"{label}, entry {position}: 'at' is out of order or outside start..now")
        previous = at


def _summarization_limit() -> Optional[int]:
    """Conversation entries at which the summarizer runs (summarizer.py), or None when it is off."""
    settings = get_settings()
    if not settings.summarization_enabled:
        return None
    return settings.conversation_summary_threshold + settings.conversation_summary_tail_size


def _check_environment(world: World) -> None:
    """install() deletes the agents and the conversation, so refuse to touch the default data dir."""
    if roster_module._DATA_DIR == paths._DEFAULT_DATA_DIR:  # the dir the writers were bound to at import
        raise RuntimeError("set OPENPOKE_DATA_DIR to a scratch dir before importing server (install wipes it)")
    if get_settings().user_identities != world["user"]["identities"]:
        raise RuntimeError("set USER_IDENTITIES to the world's user identities before importing server")


def _check_fillers_share_no_word_with_targets(fillers: List[Filler], targets: List[Dict[str, Any]]) -> None:
    target_words = {word for agent in targets for word in _words(agent["name"])}
    for filler in fillers:
        shared = _words(filler["name"]) & target_words
        if shared:
            raise ValueError(f"filler {filler['name']!r} shares {sorted(shared)} with a target name; change the word lists")


def _words(text: str) -> Set[str]:
    """Lowercase words in text."""
    return set(re.findall(r"[a-z0-9]+", text.lower()))


__all__ = ["World", "filler_agents", "fingerprint", "frozen_clock", "install", "load_world", "parse_time"]
