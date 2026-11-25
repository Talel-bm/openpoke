"""Tests for the eval world builder (evals/routing/world.py, SPEC 9.2).

The world below is a small synthetic one made for these tests; it is not the
evaluation world (evals/routing/fixtures/world.json, written by the owner).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, Iterator

import pytest

from evals.routing import world as world_module
from evals.routing.world import filler_agents, fingerprint, frozen_clock, install, load_world, parse_time
from server import paths
from server.config import get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs
from server.services.execution import log_store as log_store_module
from server.services.execution import roster as roster_module

_WORLD: Dict[str, Any] = {
    "user": {"identities": ["maya@okaforbrokerage.example", "Maya Okafor"]},
    "start": "2026-10-01 09:00:00",
    "now": "2026-11-20 09:00:00",
    "agents": [
        {"id": "a1", "name": "Renewal - Alice Chen (Chen's Bistro)", "steps": [
            {"at": "2026-10-02 10:00:00", "request": "Draft the renewal quote to Alice Chen at alice@chensbistro.example"},
            {"at": "2026-10-02 10:00:20", "tool": "gmail_create_draft",
             "args": {"recipient_email": "alice@chensbistro.example", "subject": "Renewal quote",
                      "body": "Hi Alice", "cc": ["maya@okaforbrokerage.example"]},
             "result": {"data": {"id": "r-1", "message": {"id": "m-1", "threadId": "t-1"}}, "successful": True}},
            {"at": "2026-10-02 10:00:40", "response": "Draft ready for Alice Chen."},
        ]},
        {"id": "a2", "name": "Dentist appointment", "steps": [
            {"at": "2026-10-05 08:00:00", "request": "Book a cleaning with the dentist"},
        ]},
        {"id": "a3", "name": "Certificate for Moreau Renovations", "steps": [
            {"at": "2026-11-01 12:00:00", "request": "Send a certificate of insurance for Alice Moreau"},
            {"at": "2026-11-01 12:01:00", "response": "Certificate requested from the carrier."},
        ]},
    ],
    "histories": {
        "none": {"conversation": []},
        "short": {"conversation": [
            {"at": "2026-11-19 17:00:00", "user": "Did the dentist reply?"},
            {"at": "2026-11-19 17:00:05", "reply": "Not yet."},
        ]},
        "second_draft": {"conversation": [], "agent_steps": {"a3": [
            {"at": "2026-11-02 09:00:00", "tool": "gmail_create_draft",
             "args": {"recipient_email": "alice@moreaureno.example", "subject": "Certificate"},
             "result": {"data": {"id": "r-2", "message": {"id": "m-2", "threadId": "t-2"}}}},
        ]}},
    },
}


@pytest.fixture(autouse=True)
def _world_user(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(get_settings(), "user_identities_raw", ",".join(_WORLD["user"]["identities"]))
    yield
    get_agent_roster().clear()
    get_execution_agent_logs().clear_all()
    get_conversation_log().clear()


def _world() -> Dict[str, Any]:
    return copy.deepcopy(_WORLD)


def _write(tmp_path: Path, world: Dict[str, Any]) -> Path:
    path = tmp_path / "world.json"
    path.write_text(json.dumps(world), encoding="utf-8")
    return path


# --- install -----------------------------------------------------------------


def test_same_seed_gives_identical_files_and_another_seed_does_not() -> None:
    install(_world(), 40, "short", seed=1)
    first = fingerprint()
    install(_world(), 40, "short", seed=1)
    assert fingerprint() == first

    install(_world(), 40, "short", seed=2)
    assert fingerprint() != first
    install(_world(), 40, "none", seed=1)
    assert fingerprint() != first  # the conversation is part of the fingerprint


def test_fingerprint_is_the_same_for_crlf_and_lf_logs() -> None:
    install(_world(), 3, "none")
    log = paths.get_data_dir() / "execution_agents" / "dentist-appointment.log"
    lf = log.read_bytes().replace(b"\r\n", b"\n")
    log.write_bytes(lf)
    with_lf = fingerprint()
    log.write_bytes(lf.replace(b"\n", b"\r\n"))

    assert fingerprint() == with_lf


def test_targets_keep_their_ids_and_smaller_rosters_are_prefixes_of_larger_ones() -> None:
    install(_world(), 10, "none")
    small = get_agent_roster().get_records()
    install(_world(), 40, "none")
    large = get_agent_roster().get_records()

    assert [r["name"] for r in large[:3]] == [agent["name"] for agent in _WORLD["agents"]]
    assert [r["id"] for r in large] == [f"a{i}" for i in range(1, 41)]
    assert large[:10] == small


def test_tool_steps_go_through_the_ownership_hook() -> None:
    install(_world(), 3, "none")
    alice = get_agent_roster().get_records()[0]

    assert alice["open"]["drafts"] == [
        {"draft_id": "r-1", "to": "alice@chensbistro.example", "subject": "Renewal quote", "created_at": "2026-10-02 10:00:20"}
    ]
    assert alice["keys"]["thread_ids"] == ["t-1"]
    assert alice["emails"] == ["alice@chensbistro.example"]  # the user's own address is excluded
    assert alice["people"] == ["Alice Chen"]


def test_logs_are_written_by_the_log_store_at_the_step_times() -> None:
    install(_world(), 3, "none")
    entries = list(get_execution_agent_logs().iter_entries(_WORLD["agents"][0]["name"]))

    assert [(tag, ts) for tag, ts, _payload in entries] == [
        ("agent_request", "2026-10-02 10:00:00"),
        ("agent_action", "2026-10-02 10:00:20"),
        ("tool_response", "2026-10-02 10:00:20"),
        ("agent_response", "2026-10-02 10:00:40"),
    ]
    assert entries[1][2].startswith('Calling gmail_create_draft with: {"recipient_email": ')


def test_target_cards_come_from_their_logs() -> None:
    install(_world(), 3, "none")
    certificate = get_agent_roster().get_records()[2]

    assert certificate["created_at"] == "2026-11-01 12:00:00"
    assert certificate["last_active_at"] == "2026-11-01 12:01:00"
    assert certificate["request_count"] == 1
    assert certificate["summary"].startswith("Send a certificate of insurance for Alice Moreau")


def test_filler_cards_equal_what_refresh_card_builds_from_their_logs() -> None:
    install(_world(), 40, "none")
    roster = get_agent_roster()
    installed = roster.get_records()

    for record in installed[3:]:
        assert roster.refresh_card(record["name"])
    assert roster.get_records() == installed


def test_fillers_have_cards_but_no_people_emails_keys_or_open_items() -> None:
    install(_world(), 40, "none")
    start, now = parse_time(_WORLD["start"]), parse_time(_WORLD["now"])

    for record in get_agent_roster().get_records()[3:]:
        assert record["summary"] and record["request_count"] == 1
        assert record["people"] == [] and record["emails"] == []
        assert not any(record["keys"].values()) and not any(record["open"].values())
        assert start <= parse_time(record["created_at"]) < parse_time(record["last_active_at"]) <= now


def test_filler_activity_is_spread_so_targets_are_not_always_the_most_recent() -> None:
    install(_world(), 40, "none")
    records = get_agent_roster().get_records()
    latest_target = max(record["last_active_at"] for record in records[:3])

    assert any(record["last_active_at"] > latest_target for record in records[3:])
    assert any(record["last_active_at"] < latest_target for record in records[3:])


def test_filler_names_share_no_word_with_target_names() -> None:
    target_words = {w for agent in _WORLD["agents"] for w in world_module._words(agent["name"])}
    names = [f["name"] for f in filler_agents(1600, 0, parse_time(_WORLD["start"]), parse_time(_WORLD["now"]))]

    assert len(set(names)) == 1600
    assert all(not world_module._words(name) & target_words for name in names)


def test_install_refuses_fillers_that_share_a_word_with_a_target() -> None:
    world = _world()
    shared = filler_agents(1, 0, parse_time(world["start"]), parse_time(world["now"]))[0]["name"].split()[1]
    world["agents"][1]["name"] = f"{shared} appointment"

    with pytest.raises(ValueError, match="shares"):
        install(world, 400, "none")


def test_fillers_for_a_larger_count_extend_those_for_a_smaller_one() -> None:
    start, now = parse_time(_WORLD["start"]), parse_time(_WORLD["now"])
    assert filler_agents(1600, 7, start, now)[:25] == filler_agents(25, 7, start, now)


def test_history_is_replayed_into_the_conversation_log() -> None:
    install(_world(), 3, "short")
    entries = list(get_conversation_log().iter_entries())

    assert [(tag, ts, text) for tag, ts, text in entries] == [
        ("user_message", "2026-11-19 17:00:00", "Did the dentist reply?"),
        ("poke_reply", "2026-11-19 17:00:05", "Not yet."),
    ]


def test_a_history_variant_can_add_steps_to_a_target() -> None:
    install(_world(), 3, "second_draft")
    certificate = get_agent_roster().get_records()[2]
    assert [d["draft_id"] for d in certificate["open"]["drafts"]] == ["r-2"]
    assert certificate["last_active_at"] == "2026-11-02 09:00:00"

    install(_world(), 3, "none")
    assert get_agent_roster().get_records()[2]["open"]["drafts"] == []


def test_install_replaces_the_previous_state() -> None:
    install(_world(), 40, "short")
    install(_world(), 3, "none")

    assert len(get_agent_roster().get_records()) == 3
    assert len(get_execution_agent_logs().list_agents()) == 3
    assert list(get_conversation_log().iter_entries()) == []


def test_install_refuses_the_default_data_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    install(_world(), 3, "none")
    monkeypatch.setattr(roster_module, "_DATA_DIR", paths._DEFAULT_DATA_DIR)

    with pytest.raises(RuntimeError, match="OPENPOKE_DATA_DIR"):
        install(_world(), 3, "none")
    assert len(get_agent_roster().get_records()) == 3  # refused before anything was cleared


def test_install_refuses_when_user_identities_differ(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "user_identities_raw", "someone@else.example")
    with pytest.raises(RuntimeError, match="USER_IDENTITIES"):
        install(_world(), 3, "none")


@pytest.mark.parametrize("size, history", [(2, "none"), (3, "missing")])
def test_install_rejects_bad_arguments(size: int, history: str) -> None:
    with pytest.raises(ValueError):
        install(_world(), size, history)


def test_frozen_clock_restores_the_real_clock_after_an_error() -> None:
    originals = [module.now_in_user_timezone for module in world_module._CLOCK_MODULES]
    with pytest.raises(KeyError):
        with frozen_clock(parse_time(_WORLD["now"])) as clock:
            assert log_store_module.now_in_user_timezone is clock
            raise KeyError("boom")
    assert [module.now_in_user_timezone for module in world_module._CLOCK_MODULES] == originals


# --- load_world --------------------------------------------------------------


def test_load_world_accepts_a_valid_world(tmp_path: Path) -> None:
    assert load_world(_write(tmp_path, _world())) == _WORLD


def _too_long_history(world: Dict[str, Any]) -> None:
    world["histories"]["long"] = {"conversation": [{"at": "2026-11-19 17:00:00", "user": "hi"}] * 108}


@pytest.mark.parametrize(
    "break_it, message",
    [
        (lambda w: w["agents"][1].update(id="a7"), "must have id a2"),
        (lambda w: w["agents"][1]["steps"][0].update(response="x"), "exactly one of"),
        (lambda w: w["agents"][1]["steps"][0].pop("request"), "exactly one of"),
        (lambda w: w["agents"][1].update(steps=[]), "has no steps"),
        (lambda w: w["agents"][1].update(name="Renewal: Alice Chen (Chen's Bistro)"), "share a slug"),
        (lambda w: w["agents"][0]["steps"][2].update(at="2026-10-02 09:00:00"), "out of order"),
        (lambda w: w["agents"][1]["steps"][0].update(at="2026-11-21 09:00:00"), "outside start..now"),
        (lambda w: w["histories"]["short"]["conversation"][0].update(at="2026-09-01 09:00:00"), "outside start..now"),
        (lambda w: w["histories"]["none"].pop("conversation"), "missing field 'conversation'"),
        (lambda w: w["histories"].update(old=[]), "must be an object"),
        (lambda w: w["histories"]["second_draft"]["agent_steps"].update(a9=[]), "unknown agent a9"),
        (lambda w: w["histories"]["second_draft"]["agent_steps"]["a3"][0].update(at="2026-11-01 11:00:00"),
         "history 'second_draft', agent a3, entry 1: 'at' is out of order"),
        (lambda w: w.update(start=w["now"]), "start must be before now"),
        (_too_long_history, "too long"),
        (lambda w: w.pop("histories"), "missing field 'histories'"),
        (lambda w: w["user"].update(identities="maya@okaforbrokerage.example"), "must be a list"),
    ],
)
def test_load_world_rejects_invalid_worlds(tmp_path: Path, break_it: Any, message: str) -> None:
    world = _world()
    break_it(world)
    with pytest.raises(ValueError, match=message):
        load_world(_write(tmp_path, world))
