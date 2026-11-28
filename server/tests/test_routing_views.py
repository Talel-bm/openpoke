"""Tests for the routing designs' views and tools: D0 parity with upstream, D1 cards and agent_id, D2 view and tools."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator, List, Optional

import pytest
from pydantic import ValidationError

from evals.routing.world import install, load_world
from server.agents.interaction_agent import agent, tools
from server.agents.interaction_agent.agent import _render_active_agents
from server.agents.interaction_agent.routing_prompt import D3_EDITS, ROUTING_EDITS, apply_routing_edits
from server.config import Settings, get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs
from server.services.execution import roster as roster_module
from server.services.execution.cards import render_card

# sha256 of json.dumps(TOOL_SCHEMAS, sort_keys=True) on upstream main: D0 must send these bytes.
_UPSTREAM_SCHEMAS_SHA256 = "3d957311ef46de6c7f5f2fc8eb173c4c213e7d45330c5ddf90f39a720b20b5bc"


@pytest.fixture
def executed(monkeypatch: pytest.MonkeyPatch) -> Iterator[List[str]]:
    """Empty roster and logs with two agents (a1, a2); records the names dispatched to."""
    names: List[str] = []

    async def _fake_execute(agent_name: str, instructions: str) -> SimpleNamespace:
        names.append(agent_name)
        return SimpleNamespace(success=True)

    monkeypatch.setattr(tools._EXECUTION_BATCH_MANAGER, "execute_agent", _fake_execute)
    monkeypatch.setattr(roster_module, "_now", lambda: "2026-11-25 09:00:00")  # one timestamp: no hot-set drift
    roster, logs = get_agent_roster(), get_execution_agent_logs()
    roster.clear()
    logs.clear_all()
    roster.add_agent("Renewal - Alice Chen")
    roster.add_agent("Dentist")
    try:
        yield names
    finally:
        roster.clear()
        logs.clear_all()


def _design(monkeypatch: pytest.MonkeyPatch, design: str) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", design)


def _send(**kwargs: str) -> tools.ToolResult:
    async def _run() -> tools.ToolResult:
        result = tools.send_message_to_agent(**kwargs)
        for _ in range(3):
            await asyncio.sleep(0)  # let the dispatched task run
        return result

    return asyncio.run(_run())


def _state() -> tuple:
    roster = get_agent_roster()
    roster.load()
    return roster.get_records(), get_execution_agent_logs().list_agents()


def test_d0_tool_schemas_are_upstream(monkeypatch: pytest.MonkeyPatch) -> None:
    _design(monkeypatch, "D0")
    schemas = tools.get_tool_schemas()
    assert schemas is tools.TOOL_SCHEMAS
    assert hashlib.sha256(json.dumps(schemas, sort_keys=True).encode()).hexdigest() == _UPSTREAM_SCHEMAS_SHA256


def test_d1_schema_adds_agent_id_and_requires_only_instructions(monkeypatch: pytest.MonkeyPatch) -> None:
    _design(monkeypatch, "D1")
    schemas = {schema["function"]["name"]: schema["function"] for schema in tools.get_tool_schemas()}
    parameters = schemas["send_message_to_agent"]["parameters"]
    assert list(parameters["properties"]) == ["agent_id", "agent_name", "instructions"]
    assert parameters["required"] == ["instructions"]
    assert hashlib.sha256(json.dumps(tools.TOOL_SCHEMAS, sort_keys=True).encode()).hexdigest() == _UPSTREAM_SCHEMAS_SHA256


def test_d0_renders_names_only_even_when_cards_exist(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D0")
    get_agent_roster().update_agent("Dentist", lambda record: record.update(summary="Book a cleaning"))
    assert _render_active_agents() == '<agent name="Renewal - Alice Chen" />\n<agent name="Dentist" />'


def test_d1_renders_every_card(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D1")
    roster = get_agent_roster()
    roster.update_agent("Dentist", lambda record: record.update(summary="Book a cleaning"))
    rendered = _render_active_agents()
    assert rendered == "\n".join(render_card(record) for record in roster.get_records())
    assert 'id="a1"' in rendered and 'id="a2"' in rendered and "Book a cleaning" in rendered

    roster.clear()
    assert _render_active_agents() == "None"


def test_agent_id_dispatches_to_the_stored_name(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D1")
    result = _send(agent_id="a1", agent_name="Something else", instructions="Send the renewal quote")

    assert result.success
    assert result.payload == {"status": "submitted", "agent_name": "Renewal - Alice Chen", "new_agent_created": False}
    assert executed == ["Renewal - Alice Chen"]
    assert get_agent_roster().get_agents() == ["Renewal - Alice Chen", "Dentist"]
    requests = [entry for entry in get_execution_agent_logs().iter_entries("Renewal - Alice Chen") if entry[0] == "agent_request"]
    assert [entry[2] for entry in requests] == ["Send the renewal quote"]


def test_unknown_agent_id_changes_nothing(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D1")
    before = _state()
    result = _send(agent_id="a99", agent_name="Dentist", instructions="Send it")

    assert not result.success
    assert result.payload["error"].startswith("UNKNOWN_AGENT: no agent with id 'a99'")
    assert executed == []
    assert _state() == before


@pytest.mark.parametrize("kwargs", [{"instructions": "Send it"}, {"agent_id": "a1"}, {"agent_name": "Dentist"}])
def test_missing_target_or_instructions_is_an_error(
    monkeypatch: pytest.MonkeyPatch, executed: List[str], kwargs: dict
) -> None:
    _design(monkeypatch, "D1")
    before = _state()
    result = _send(**kwargs)

    assert not result.success
    assert result.payload["error"].startswith("Missing required arguments")
    assert executed == []
    assert _state() == before


def test_d1_unknown_name_creates_an_agent(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D1")
    result = _send(agent_name="Gym membership", instructions="Cancel it")

    assert result.payload["new_agent_created"] is True
    assert executed == ["Gym membership"]
    assert get_agent_roster().find_agent("Gym membership")["id"] == "a3"


def test_find_agent_by_id_returns_a_copy(executed: List[str]) -> None:
    roster = get_agent_roster()
    record = roster.find_agent_by_id("a2")
    assert record["name"] == "Dentist"
    record["name"] = "changed"
    assert roster.find_agent_by_id("a2")["name"] == "Dentist"
    assert roster.find_agent_by_id("a99") is None


def test_routing_design_setting_is_checked() -> None:
    assert Settings(routing_design=" d1 ").routing_design == "D1"
    assert Settings(routing_design="D3").routing_design == "D3"
    for bad in ("D9", "D4", ""):
        with pytest.raises(ValidationError, match="ROUTING_DESIGN must be one of D0, D1, D2, D3"):
            Settings(routing_design=bad)


@pytest.mark.parametrize("value, ok", [("d1", True), ("D9", False)])
def test_routing_design_from_env_is_checked_at_startup(tmp_path: Path, value: str, ok: bool) -> None:
    # The env value is the field's default, which pydantic skips unless validate_default is set.
    env = {**os.environ, "ROUTING_DESIGN": value, "OPENPOKE_DATA_DIR": str(tmp_path)}
    code = "from server.config import get_settings; print(get_settings().routing_design)"
    repo_root = Path(__file__).resolve().parents[2]
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=repo_root, env=env, capture_output=True, text=True, timeout=60
    )
    if ok:
        assert done.returncode == 0 and done.stdout.strip() == "D1"
    else:
        assert done.returncode != 0 and "ROUTING_DESIGN must be one of D0, D1, D2, D3, got 'D9'" in done.stderr


def test_routing_design_defaults_to_d3(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "ROUTING_DESIGN"}
    env["OPENPOKE_DATA_DIR"] = str(tmp_path)
    code = "from server.config import get_settings; print(get_settings().routing_design)"
    repo_root = Path(__file__).resolve().parents[2]
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=repo_root, env=env, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0 and done.stdout.strip() == "D3"


@pytest.mark.parametrize("value, expected", [(None, "True"), ("1", "True"), ("0", "False"), ("false", "False")])
def test_context_tiebreak_is_on_unless_turned_off(tmp_path: Path, value: Optional[str], expected: str) -> None:
    env = {k: v for k, v in os.environ.items() if k != "ROUTE_CONTEXT_TIEBREAK"}
    if value is not None:
        env["ROUTE_CONTEXT_TIEBREAK"] = value
    env["OPENPOKE_DATA_DIR"] = str(tmp_path)
    code = "from server.config import get_settings; print(get_settings().route_context_tiebreak)"
    repo_root = Path(__file__).resolve().parents[2]
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=repo_root, env=env, capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0 and done.stdout.strip() == expected


def _call(tool: str, /, **args: Any) -> tools.ToolResult:
    """A tool call through the real dispatcher, inside an event loop."""
    async def _run() -> tools.ToolResult:
        result = tools.handle_tool_call(tool, args)
        for _ in range(3):
            await asyncio.sleep(0)
        return result

    return asyncio.run(_run())


def test_prompt_is_upstream_in_d0_d1_and_edited_in_d2(monkeypatch: pytest.MonkeyPatch) -> None:
    upstream = (Path(agent.__file__).parent / "system_prompt.md").read_text(encoding="utf-8").strip()
    for design in ("D0", "D1"):
        _design(monkeypatch, design)
        assert agent.build_system_prompt() == upstream
    _design(monkeypatch, "D2")
    routed = agent.build_system_prompt()
    for old, new in ROUTING_EDITS:
        assert routed.count(new) == 1 and (old in new or old not in routed)
    assert "search_agents(query)" in routed and "as much concurrent calls" not in routed


def test_d0_prompt_does_not_depend_on_the_routing_anchors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent, "SYSTEM_PROMPT", "an upstream prompt without the anchors")
    _design(monkeypatch, "D0")
    assert agent.build_system_prompt() == "an upstream prompt without the anchors"


def test_d3_prompt_is_d2_plus_its_own_edits(monkeypatch: pytest.MonkeyPatch) -> None:
    _design(monkeypatch, "D2")
    d2 = agent.build_system_prompt()
    _design(monkeypatch, "D3")
    d3 = agent.build_system_prompt()
    for old, new in D3_EDITS:
        assert d2.count(old) == 1 and d3.count(new) == 1
        assert d3.replace(new, old) == d2  # nothing else differs
    assert "`<open_items>`" in d3 and "`<open_items>`" not in d2
    _design(monkeypatch, "D2")
    assert agent.build_system_prompt() == d2  # building D3's prompt didn't replace D2's


def test_routing_edits_fail_when_an_anchor_is_missing() -> None:
    with pytest.raises(ValueError, match="found 0 times"):
        apply_routing_edits("a prompt without the anchors")


def test_d2_view_shows_hot_set_and_matches_with_a_footer(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D2")
    monkeypatch.setattr(get_settings(), "hot_set_size", 3)
    monkeypatch.setattr(get_settings(), "view_k", 8)
    roster = get_agent_roster()
    roster.add_agents([f"Chore {n}" for n in range(13)] + ["Gym membership"])  # a3..a15, a16
    log = get_conversation_log()
    log.clear()
    try:
        log.record_user_message("cancel my gym membership")
        lines = _render_active_agents().split("\n")
    finally:
        log.clear()

    shown = [line.split('"')[1] for line in lines[:-1]]
    assert shown == ["a1", "a2", "a3", "a16"]  # hot set (ties: roster order), then the match
    assert lines[-1] == "12 other agents not shown; use search_agents(query)"


@pytest.mark.parametrize("design", ["D2", "D3"])
def test_view_says_when_agents_are_archived(monkeypatch: pytest.MonkeyPatch, executed: List[str], design: str) -> None:
    """Without the footer an archived owner would just vanish, inviting a duplicate create_agent."""
    _design(monkeypatch, design)
    get_agent_roster().update_agent("Dentist", lambda record: record.update(status="archived"))

    lines = _render_active_agents().split("\n")

    assert [line.split('"')[1] for line in lines[:-1]] == ["a1"]
    assert lines[-1] == "1 archived agent not shown; use search_agents(query, include_archived=true)"


def test_d2_tool_schemas(monkeypatch: pytest.MonkeyPatch) -> None:
    _design(monkeypatch, "D2")
    schemas = {schema["function"]["name"]: schema["function"] for schema in tools.get_tool_schemas()}
    assert list(schemas) == ["send_message_to_agent", "send_message_to_user", "send_draft", "wait", "create_agent", "search_agents"]
    assert "Never creates an agent" in schemas["send_message_to_agent"]["description"]
    assert "Exact name of an existing agent" in schemas["send_message_to_agent"]["parameters"]["properties"]["agent_name"]["description"]
    assert schemas["send_message_to_agent"]["parameters"]["required"] == ["instructions"]
    assert hashlib.sha256(json.dumps(tools.TOOL_SCHEMAS, sort_keys=True).encode()).hexdigest() == _UPSTREAM_SCHEMAS_SHA256


@pytest.mark.parametrize("target", [{"agent_name": "Gym membership"}, {"agent_id": "a99"}])
def test_d2_unknown_agent_is_refused_with_a_hint(monkeypatch: pytest.MonkeyPatch, executed: List[str], target: dict) -> None:
    _design(monkeypatch, "D2")
    before = _state()
    result = _call("send_message_to_agent", instructions="Cancel it", **target)

    assert not result.success
    assert result.payload["error"].startswith("UNKNOWN_AGENT: ")
    assert result.payload["error"].endswith("; use search_agents or create_agent")
    assert executed == [] and _state() == before


def test_d1_unknown_id_has_no_search_hint(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D1")
    assert _call("send_message_to_agent", agent_id="a99", instructions="x").payload["error"] == "UNKNOWN_AGENT: no agent with id 'a99'"


def test_create_agent_creates_and_dispatches(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D2")
    result = _call("create_agent", name="Gym membership", instructions="Cancel it", reason="new personal task")

    assert result.payload == {"status": "submitted", "agent_name": "Gym membership", "new_agent_created": True}
    assert executed == ["Gym membership"]
    assert get_agent_roster().find_agent("Gym membership")["id"] == "a3"


@pytest.mark.parametrize("name, error", [("dentist!", 'EXISTS: a2 "Dentist" already uses this name'), ("  ", "Missing required arguments")])
def test_create_agent_refuses_a_taken_or_empty_name(
    monkeypatch: pytest.MonkeyPatch, executed: List[str], name: str, error: str
) -> None:
    _design(monkeypatch, "D2")
    before = _state()
    result = _call("create_agent", name=name, instructions="Book a cleaning", reason="new")

    assert not result.success and result.payload["error"].startswith(error)
    assert executed == [] and _state() == before


def test_search_agents_returns_cards_up_to_the_limit(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D2")
    monkeypatch.setattr(get_settings(), "search_limit", 1)
    get_agent_roster().add_agent("Dentist follow-up")

    result = _call("search_agents", query="dentist")
    assert result.success
    assert result.payload == {"agents": [render_card(get_agent_roster().find_agent_by_id("a2"))]}


@pytest.mark.parametrize("design", ["D0", "D1"])
def test_view_tools_do_not_exist_before_d2(monkeypatch: pytest.MonkeyPatch, executed: List[str], design: str) -> None:
    _design(monkeypatch, design)
    before = _state()
    for name, args in (("create_agent", {"name": "Gym", "instructions": "x", "reason": "y"}), ("search_agents", {"query": "x"})):
        assert _call(name, **args).payload == {"error": f"Unknown tool: {name}"}
    assert executed == [] and _state() == before


def test_d3_tools_are_d2_tools_plus_confirmed_new(monkeypatch: pytest.MonkeyPatch) -> None:
    _design(monkeypatch, "D2")
    d2 = tools.get_tool_schemas()
    _design(monkeypatch, "D3")
    d3 = tools.get_tool_schemas()

    create = next(schema for schema in d3 if schema["function"]["name"] == "create_agent")["function"]["parameters"]
    assert "confirmed_new" not in create["required"]
    assert create["properties"].pop("confirmed_new")["type"] == "boolean"
    assert d3 == d2  # nothing else differs, and D2's schemas weren't changed in place


@pytest.mark.parametrize("design", ["D0", "D1", "D2", "D3"])
def test_d3_blocks_only_in_d3(monkeypatch: pytest.MonkeyPatch, executed: List[str], design: str) -> None:
    _design(monkeypatch, design)
    content = agent.prepare_message_with_history("hi", "")[0]["content"]

    if design != "D3":
        assert "<open_items>" not in content and "<routing_hints>" not in content
        return
    order = ["</active_agents>", "<open_items>", "<routing_hints>", "<new_user_message>"]
    assert [content.index(tag) for tag in order] == sorted(content.index(tag) for tag in order)
    assert "<open_items>\nNone\n</open_items>" in content and "<routing_hints>\nNone\n</routing_hints>" in content


def test_d3_hints_only_on_user_turns(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D3")
    log = get_conversation_log()
    log.clear()
    try:
        log.record_user_message("Ask #a2 and #a1")  # the runtime logs the message before building the prompt
        user_turn = agent.prepare_message_with_history("Ask #a2 and #a1", "")[0]["content"]
        agent_turn = agent.prepare_message_with_history("Done.", "", message_type="agent")[0]["content"]
    finally:
        log.clear()

    assert "<routing_hints>\nSeveral owners match: a1 (id a1) and a2 (id a2)\n</routing_hints>" in user_turn
    assert "<routing_hints>\nNone\n</routing_hints>" in agent_turn


def test_d3_hints_are_escaped(monkeypatch: pytest.MonkeyPatch, executed: List[str]) -> None:
    _design(monkeypatch, "D3")
    monkeypatch.setattr(agent, "render_hints", lambda *_args: 'Likely owner: a1 (draft "<b>Quote</b> & terms")')
    content = agent.prepare_message_with_history("hi", "")[0]["content"]
    assert 'Likely owner: a1 (draft "&lt;b&gt;Quote&lt;/b&gt; &amp; terms")' in content


@pytest.mark.parametrize(
    "history, message, hints",
    [  # dev cases C01, C02, B01; the hints only, not the gold labels' outcome
        ("draft_chen", "Yep, send it.", "Likely owner: a1 (owns the open draft to alice@chensbistro.ca"),
        ("two_drafts", "Yep, send it.", "Several owners match: a1 (owns the open draft"),
        ("none", "Email Alice the updated documents.", "Several owners match: a1 (first name of Alice Chen) and a2"),
    ],
)
def test_d3_blocks_on_the_real_world(monkeypatch: pytest.MonkeyPatch, history: str, message: str, hints: str) -> None:
    world = load_world(Path(__file__).resolve().parents[2] / "evals" / "routing" / "fixtures" / "world.json")
    monkeypatch.setattr(get_settings(), "user_identities_raw", ",".join(world["user"]["identities"]))
    _design(monkeypatch, "D3")
    install(world, 400, history)
    try:
        get_conversation_log().record_user_message(message)
        content = agent.prepare_message_with_history(message, "")[0]["content"]
    finally:
        get_agent_roster().clear()
        get_execution_agent_logs().clear_all()
        get_conversation_log().clear()

    assert content.split("<routing_hints>\n")[1].startswith(hints)
    items = content.split("<open_items>\n")[1].split("\n</open_items>")[0].split("\n")
    if history == "two_drafts":  # every open draft is listed, with the agent that owns it
        assert sorted(line.split(":")[0] for line in items) == ["a1", "a8"]
        assert all(" draft to " in line for line in items)
