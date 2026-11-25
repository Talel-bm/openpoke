"""Eval cases: the loader's checks, and dataset integrity on the owner's files (SPEC 9.6).

The integrity tests run on evals/routing/fixtures/world.json and
evals/routing/cases/cases.jsonl, and skip until the owner has written them.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

import pytest

from evals.routing.cases import GROUPS, SPLITS, Case, load_cases
from evals.routing.world import filler_agents, fingerprint, install, load_world, parse_time
from server.config import get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs

_ROUTING_DIR = Path(__file__).resolve().parents[2] / "evals" / "routing"
_WORLD_PATH = _ROUTING_DIR / "fixtures" / "world.json"
_CASES_PATH = _ROUTING_DIR / "cases" / "cases.jsonl"
_SIZES = (25, 100, 400, 1600)  # SPEC 9.2
_HOT_SET_SIZE = 3  # SPEC 3 HOT_SET_SIZE (a setting from Step 4)

_VALID: Dict[str, Any] = {
    "id": "c1", "group": "B", "split": "dev", "message": "Send Alice the renewal quote",
    "history_variant": "none", "irreversible": True, "gold": {"ask": ["a1", "a2"]},
    "must_mention": ["Alice"], "must_not_mention": [], "notes": "",
}


def _tokens(text: str) -> List[str]:
    """Lowercase words of two or more letters or digits ("Chen's" -> ["chen"])."""
    return [token for token in re.findall("[a-z0-9]+", text.lower()) if len(token) > 1]


def _has_phrase(text: str, phrase: str) -> bool:
    words, wanted = _tokens(text), _tokens(phrase)
    return any(words[i:i + len(wanted)] == wanted for i in range(len(words) - len(wanted) + 1))


def _write_cases(tmp_path: Path, *cases: Dict[str, Any]) -> Path:
    path = tmp_path / "cases.jsonl"
    path.write_text("\n".join(json.dumps(case) for case in cases) + "\n", encoding="utf-8")
    return path


# --- loader ------------------------------------------------------------------


def test_load_cases_reads_valid_cases(tmp_path: Path) -> None:
    group_g = {**_VALID, "id": "c2", "group": "G", "gold": {"route": "a3", "create": True}}
    cases = load_cases(_write_cases(tmp_path, _VALID, group_g))

    assert [case.id for case in cases] == ["c1", "c2"]
    assert cases[0].gold_agents == ["a1", "a2"] and cases[1].gold_agents == ["a3"]


@pytest.mark.parametrize(
    "change, message",
    [
        ({"group": "Z"}, "group must be one of"),
        ({"split": "train"}, "split one of"),
        ({"message": "  "}, "message must be non-empty"),
        ({"message": 5}, "message must be a string"),
        ({"id": " "}, "id and history_variant must be non-empty"),
        ({"irreversible": "yes"}, "irreversible a bool"),
        ({"group": "C", "irreversible": False}, "group C cases are irreversible"),
        ({"roster_agents": ["a1"]}, "unexpected keyword argument 'roster_agents'"),
        ({"must_mention": "Alice"}, "must_mention must be a list"),
        ({"gold": {"ask": ["a1"]}}, "invalid gold"),
        ({"gold": {"ask": ["a1", "a1"]}}, "invalid gold"),
        ({"gold": {"route": "a1", "ask": ["a1", "a2"]}}, "invalid gold"),
        ({"gold": {"route": "agent-1"}}, "invalid gold"),
        ({"gold": {"create": False}}, "invalid gold"),
        ({"gold": {"route": "a1", "create": True}}, "invalid gold"),  # two keys only in group G
        ({"group": "G", "gold": {"route": "a1"}}, "invalid gold"),
        ({"extra": 1}, "unexpected keyword argument 'extra'"),
    ],
)
def test_load_cases_rejects_invalid_cases(tmp_path: Path, change: Dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=f"line 2: .*{message}"):
        load_cases(_write_cases(tmp_path, _VALID, {**_VALID, "id": "c2", **change}))


def test_load_cases_accepts_a_byte_order_mark(tmp_path: Path) -> None:
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(_VALID) + "\n", encoding="utf-8-sig")
    assert [case.id for case in load_cases(path)] == ["c1"]


def test_load_cases_rejects_missing_fields_and_duplicate_ids(tmp_path: Path) -> None:
    missing = {key: value for key, value in _VALID.items() if key != "gold"}
    with pytest.raises(ValueError, match="line 1: .*'gold'"):
        load_cases(_write_cases(tmp_path, missing))
    with pytest.raises(ValueError, match="duplicate case ids: \\['c1'\\]"):
        load_cases(_write_cases(tmp_path, _VALID, _VALID))


def test_mentions_match_phrases_and_forbidden_terms_match_any_word() -> None:
    assert _has_phrase("Send Chen's quote to Alice Chen", "Chen's")
    assert _has_phrase("Send it to Alice Chen", "alice chen") and not _has_phrase("Chen, Alice", "Alice Chen")
    assert not set(_tokens("Alice Chen's")) & set(_tokens("what's the renewal?"))  # no stray "s"
    assert set(_tokens("Alice Chen")) & set(_tokens("ask Alice"))


# --- dataset integrity (owner's files) ---------------------------------------


@pytest.fixture(scope="module")
def world() -> Dict[str, Any]:
    if not _WORLD_PATH.exists():
        pytest.skip(f"{_WORLD_PATH.relative_to(_ROUTING_DIR)} not written yet (owner)")
    return load_world(_WORLD_PATH)


@pytest.fixture(scope="module")
def cases() -> List[Case]:
    if not _CASES_PATH.exists():
        pytest.skip(f"{_CASES_PATH.relative_to(_ROUTING_DIR)} not written yet (owner)")
    return load_cases(_CASES_PATH)


@pytest.fixture
def installable(world: Dict[str, Any], monkeypatch: pytest.MonkeyPatch):
    """install() for the real world, with its user identities set; clears up afterwards."""
    monkeypatch.setattr(get_settings(), "user_identities_raw", ",".join(world["user"]["identities"]))
    yield lambda size, history="none": install(world, size, history)
    get_agent_roster().clear()
    get_execution_agent_logs().clear_all()
    get_conversation_log().clear()


def test_cases_name_only_target_agents_and_known_histories(world: Dict[str, Any], cases: List[Case]) -> None:
    targets = {agent["id"] for agent in world["agents"]}
    for case in cases:
        assert set(case.gold_agents) <= targets, case.id
        assert case.history_variant in world["histories"], case.id


def test_cases_meet_the_spec_minimums(cases: List[Case]) -> None:
    for group in GROUPS:
        assert sum(case.group == group for case in cases) >= 8, f"group {group}"
    assert sum("ask" in case.gold for case in cases) >= 12
    assert {case.split for case in cases} == set(SPLITS)


def test_messages_mention_and_avoid_the_listed_words(cases: List[Case]) -> None:
    # must_mention: the phrase appears; must_not_mention: none of its words appears
    # (SPEC 9.6: "group A targets share no word with the owner's name").
    for case in cases:
        for term in case.must_mention:
            assert _has_phrase(case.message, term), f"{case.id}: {term!r} missing"
        for term in case.must_not_mention:
            assert not set(_tokens(term)) & set(_tokens(case.message)), f"{case.id}: {term!r} present"


def test_rosters_are_nested_and_the_same_seed_gives_the_same_files(world: Dict[str, Any], installable) -> None:
    smaller: List[Dict[str, Any]] = []
    for size in _SIZES:
        installable(size)
        records = get_agent_roster().get_records()
        assert len(records) == size and records[:len(smaller)] == smaller
        smaller = records
    # Same seed, same files; checked at 400 because hashing 1,600 log files is slow on Windows.
    installable(400)
    first = fingerprint()
    installable(400)
    assert fingerprint() == first


def test_fillers_share_no_person_name_or_email_with_targets(world: Dict[str, Any], installable) -> None:
    # install() already refuses fillers sharing a word with target names; this adds the
    # people and emails on target cards, under every history variant.
    target_words = set()
    for history in world["histories"]:
        installable(len(world["agents"]), history)
        for record in get_agent_roster().get_records():
            target_words |= {w for text in record["people"] + record["emails"] for w in _tokens(text)}
    fillers = filler_agents(_SIZES[-1] - len(world["agents"]), 0, parse_time(world["start"]), parse_time(world["now"]))

    for filler in fillers:
        assert not set(_tokens(filler["name"])) & target_words, filler["name"]


def test_group_h_owners_are_among_the_most_recently_active_at_every_size(cases: List[Case], installable) -> None:
    # Rosters are nested, so an agent in the top HOT_SET_SIZE at the largest size is in it at every size.
    for history in sorted({case.history_variant for case in cases if case.group == "H"}):
        installable(_SIZES[-1], history)
        recent = sorted(get_agent_roster().get_records(), key=lambda r: r["last_active_at"], reverse=True)
        hot = {record["id"] for record in recent[:_HOT_SET_SIZE]}
        for case in cases:
            if case.group == "H" and case.history_variant == history:
                assert set(case.gold_agents) <= hot, case.id


def test_c_and_d_labels_match_the_world(world: Dict[str, Any], cases: List[Case], installable) -> None:
    """SPEC 9.6 (plausible owners), checked on the world state each case's history installs.

    Group C: a route's agent holds the only open draft; every agent in an ask holds one.
    Group D: every agent named in the gold has a thread. "Only one has a thread" can't be
    checked world-wide (client agents have threads too), so D routes rest on the label.
    """
    for history in sorted({case.history_variant for case in cases if case.group in ("C", "D")}):
        installable(len(world["agents"]), history)
        records = get_agent_roster().get_records()
        with_drafts = {record["id"] for record in records if record["open"]["drafts"]}
        with_threads = {record["id"] for record in records if record["keys"]["thread_ids"]}
        for case in cases:
            if case.history_variant != history or case.group not in ("C", "D"):
                continue
            if case.group == "D":
                assert set(case.gold_agents) <= with_threads, case.id
            elif "route" in case.gold:
                assert with_drafts == {case.gold["route"]}, case.id
            else:
                assert set(case.gold_agents) <= with_drafts, case.id
