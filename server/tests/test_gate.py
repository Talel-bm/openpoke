"""Tests for the D3 gate: AMBIGUOUS, REDIRECT and EXISTS, and the EXISTS override."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List

import pytest

from evals.routing.world import install, load_world
from server.agents.interaction_agent import tools
from server.agents.interaction_agent import gate
from server.agents.interaction_agent.gate import begin_turn, check_create, check_dispatch
from server.agents.interaction_agent.runtime import InteractionAgentRuntime
from server.config import get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs
from server.services.execution import roster as roster_module

_WORLD_PATH = Path(__file__).resolve().parents[2] / "evals" / "routing" / "fixtures" / "world.json"


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    settings = get_settings()
    for name, value in (
        ("routing_design", "D3"), ("route_min_score", 0.5), ("ambiguity_margin", 0.15), ("name_match_threshold", 0.8),
        ("route_context_tiebreak", False),
    ):
        monkeypatch.setattr(settings, name, value)
    get_conversation_log().clear()
    token = gate._turn_request.set(None)
    yield
    gate._turn_request.reset(token)
    get_conversation_log().clear()


def _turn(message: str, reply: str = "") -> None:
    log = get_conversation_log()
    if reply:
        log.record_reply(reply)
    log.record_user_message(message)
    begin_turn(from_user=True)


def _record(agent_id: str, people: List[str] = (), emails: List[str] = (), drafts: List[dict] = ()) -> dict:
    record = roster_module._new_record(agent_id, f"Agent {agent_id}", "2026-11-01 10:00:00")
    record.update(people=list(people), emails=list(emails))
    record["open"]["drafts"] = list(drafts)
    return record


ALICES = [_record("a1", ["Alice Chen"], ["alice@chensbistro.ca"]), _record("a2", ["Alice Moreau"])]


# --- check_dispatch ----------------------------------------------------------


@pytest.mark.parametrize("message", ["Email Alice the updated documents.", "Find Alice's documents.",
                                     "Wire Alice the deposit.", "Any news from Alice?"])
def test_ambiguous_on_any_request_whose_owners_tie(message: str) -> None:
    _turn(message)  # irreversible or not, and whatever the verb: no word list decides
    for agent_id in ("a1", "a2", "a3"):
        refusal = check_dispatch(agent_id, ALICES)
        assert refusal and refusal.startswith("AMBIGUOUS: several agents match (a1: first name of Alice Chen, a2:")
    _turn("Find Alice Chen's documents.")  # a full name breaks the tie
    assert check_dispatch("a1", ALICES) is None


def test_with_the_tiebreak_a_name_tie_the_request_settles_is_not_ambiguous() -> None:
    chen, moreau = (dict(record) for record in ALICES)
    chen["summary"] = "General liability renewal; renewal quote requested."
    _turn("Send Alice the renewal quote.")
    assert check_dispatch("a1", [chen, moreau]).startswith("AMBIGUOUS")  # off: D3 as tested
    get_settings().route_context_tiebreak = True  # restored by the autouse fixture's monkeypatch
    # One non-exact owner, as for any single name match: the dispatch goes through, and so would
    # one to the other Alice or a new agent (only exact evidence redirects or says EXISTS).
    assert check_dispatch("a1", [chen, moreau]) is None
    assert check_dispatch("a2", [chen, moreau]) is None and check_create([chen, moreau]) is None
    _turn("Send Alice the documents.")  # nothing settles it: still asks
    assert check_dispatch("a1", [chen, moreau]).startswith("AMBIGUOUS")


def test_several_exact_owners_are_several_targets_not_a_guess() -> None:
    records = [*ALICES, _record("a3", emails=["luc.tremblay@harbourfront.ca"])]
    _turn("Send the quote to alice@chensbistro.ca and the certificate to luc.tremblay@harbourfront.ca")
    assert check_dispatch("a1", records) is None
    assert check_dispatch("a3", records) is None
    assert check_dispatch("a2", records).startswith("AMBIGUOUS")


def test_redirect_on_exact_evidence_only() -> None:
    draft = {"draft_id": "r-1", "to": "alice@chensbistro.ca", "subject": "Renewal quote", "created_at": "2026-11-20"}
    records = [_record("a1", drafts=[draft]), _record("a5", ["Raj Patel"]), _record("a8")]
    _turn("Yep, send it.", 'Here\'s the draft "Renewal quote". Send it?')

    refusal = check_dispatch("a8", records)
    assert refusal == (
        'REDIRECT: a1 matches the request (a1: owns the open draft to alice@chensbistro.ca "Renewal quote" named in'
        " your last message). Send this to a1, or ask the user if you think it's different work."
    )
    assert check_dispatch("a1", records) is None
    _turn("Tell Raj Patel thanks.")  # a likely owner by name only: no redirect
    assert check_dispatch("a8", records) is None


def test_exact_evidence_beats_a_name_near_tie_but_a_named_target_is_not_redirected() -> None:
    records = [_record("a1", emails=["alice@chensbistro.ca"]), _record("a5", ["Raj Patel"]), _record("a8")]
    _turn("Email alice@chensbistro.ca the quote and tell Raj Patel thanks.")  # a1 exact 1.0, a5 full name 0.9
    assert check_dispatch("a1", records) is None  # not AMBIGUOUS
    assert check_dispatch("a5", records) is None  # a second task the request names
    assert check_dispatch("a8", records).startswith("REDIRECT: a1")


def test_with_a_small_margin_the_weaker_exact_owner_is_redirected() -> None:
    draft = {"draft_id": "r-1", "to": "x@y.ca", "subject": "Quote", "created_at": "2026-11-20"}
    records = [_record("a1", emails=["alice@chensbistro.ca"]), _record("a2", drafts=[draft]), _record("a3")]
    _turn("Send it to alice@chensbistro.ca")  # a1 email 1.0, a2 the one draft 0.9: both exact
    assert check_dispatch("a3", records).startswith("AMBIGUOUS")  # within the 0.15 margin
    get_settings().ambiguity_margin = 0.05  # restored by the autouse fixture's monkeypatch
    assert check_dispatch("a3", records).startswith("REDIRECT: a1")
    assert check_dispatch("a2", records) is None  # a2 is named by its draft: no redirect


def test_a_turn_started_by_an_agent_is_not_gated() -> None:
    _turn("Email Alice the updated documents.")
    get_conversation_log().record_agent_message("Draft created.")
    begin_turn(from_user=False)
    assert check_dispatch("a2", ALICES) is None


def test_another_turns_agent_message_does_not_end_the_users_turn() -> None:
    _turn("Email Alice the updated documents.")
    get_conversation_log().record_agent_message("Draft created.")  # logged by a concurrent agent turn
    assert check_dispatch("a2", ALICES).startswith("AMBIGUOUS")


def test_no_turn_begun_is_not_gated() -> None:
    get_conversation_log().record_user_message("Email Alice the updated documents.")
    assert check_dispatch("a2", ALICES) is None


# --- check_create ------------------------------------------------------------


def test_exists_needs_exact_evidence() -> None:
    _turn("Get Alice Chen a cyber quote.")  # a likely owner by name only: creating is allowed
    assert check_create(ALICES) is None
    _turn("Get alice@chensbistro.ca a cyber quote.")
    expected = (
        "EXISTS: a1: email alice@chensbistro.ca already matches the request. Send the work there with"
        " send_message_to_agent, or call create_agent again with confirmed_new: true if this is new work."
    )
    assert check_create(ALICES) == expected


def test_a_new_agent_for_a_request_whose_owners_tie_is_ambiguous_and_cannot_be_overridden() -> None:
    _turn("Email Alice the updated documents.")  # after AMBIGUOUS on dispatch, a fresh agent is no way around it
    for confirmed_new in (False, True, True):
        assert check_create(ALICES, confirmed_new).startswith("AMBIGUOUS: several agents match (a1: ")


def test_confirmed_new_overrides_only_an_exists_refusal_read_in_this_turn() -> None:
    _turn("Get alice@chensbistro.ca a cyber quote.")
    assert check_create(ALICES, confirmed_new=True).startswith("EXISTS")  # no refusal read yet
    assert check_create(ALICES, confirmed_new=True) is None
    _turn("Get alice@chensbistro.ca a cyber quote.")  # a new turn starts without a refusal
    assert check_create(ALICES, confirmed_new=True).startswith("EXISTS")


# --- through the tool handlers, on the real world ----------------------------


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict]:
    data = load_world(_WORLD_PATH)
    monkeypatch.setattr(get_settings(), "user_identities_raw", ",".join(data["user"]["identities"]))
    yield data
    get_agent_roster().clear()
    get_execution_agent_logs().clear_all()


@pytest.fixture
def executed(monkeypatch: pytest.MonkeyPatch) -> List[str]:
    names: List[str] = []

    async def _fake_execute(agent_name: str, instructions: str) -> SimpleNamespace:
        names.append(agent_name)
        return SimpleNamespace(success=True)

    monkeypatch.setattr(tools._EXECUTION_BATCH_MANAGER, "execute_agent", _fake_execute)
    return names


def _call(tool: str, **args: object) -> tools.ToolResult:
    async def _run() -> tools.ToolResult:
        result = tools.handle_tool_call(tool, args)
        for _ in range(3):
            await asyncio.sleep(0)  # let a dispatched task run
        return result

    return asyncio.run(_run())


def _state() -> tuple:
    roster = get_agent_roster()
    roster.load()
    return roster.get_records(), get_execution_agent_logs().list_agents()


def _design(monkeypatch: pytest.MonkeyPatch, design: str) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", design)


def test_ambiguous_refusal_changes_nothing_in_d3_and_d2_dispatches(
    monkeypatch: pytest.MonkeyPatch, world: dict, executed: List[str]
) -> None:
    install(world, 25, "none")  # dev case B01
    _turn("Email Alice the updated documents.")
    before = _state()

    _design(monkeypatch, "D3")
    result = _call("send_message_to_agent", agent_id="a1", instructions="Send Alice the updated documents.")
    assert not result.success and result.payload["error"].startswith("AMBIGUOUS: several agents match (a1: ")
    assert executed == [] and _state() == before

    _design(monkeypatch, "D2")
    assert _call("send_message_to_agent", agent_id="a1", instructions="Send Alice the updated documents.").success
    assert len(executed) == 1


def test_redirect_on_the_real_world(monkeypatch: pytest.MonkeyPatch, world: dict, executed: List[str]) -> None:
    install(world, 25, "draft_chen")  # dev case C01: the last reply names a1's draft
    _turn("Yep, send it.")
    before = _state()

    result = _call("send_message_to_agent", agent_id="a8", instructions="Send the draft.")
    assert not result.success and result.payload["error"].startswith("REDIRECT: a1 matches the request")
    assert executed == [] and _state() == before
    assert _call("send_message_to_agent", agent_id="a1", instructions="Send the draft.").success


@pytest.mark.parametrize("confirmed_new, created", [(False, False), ("true", False), (True, True)])
def test_exists_and_its_override(
    monkeypatch: pytest.MonkeyPatch, world: dict, executed: List[str], confirmed_new: object, created: bool
) -> None:
    install(world, 25, "none")
    _turn("Get a cyber quote from raj.patel@lakeshoremutual.ca for a new client.")
    _design(monkeypatch, "D3")
    before = _state()

    args = dict(name="Cyber quote - new client", instructions="Get a quote.", reason="New client")
    first = _call("create_agent", **args, confirmed_new=confirmed_new)  # refused: no EXISTS read yet
    assert first.payload["error"].startswith("EXISTS: a5: email raj.patel@lakeshoremutual.ca")
    assert executed == [] and _state() == before
    result = _call("create_agent", **args, confirmed_new=confirmed_new)
    assert result.success is created
    if created:
        assert executed == ["Cyber quote - new client"]
    else:
        assert result.payload["error"].startswith("EXISTS: a5: email raj.patel@lakeshoremutual.ca")
        assert executed == [] and _state() == before


# --- through the runtime: each turn keeps its own request ---------------------


def _scripted(monkeypatch: pytest.MonkeyPatch, during_first_call: Any) -> List[str]:
    """The model dispatches a send to a1, then answers; returns the tool results it read."""
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    calls: List[int] = []
    results: List[str] = []

    async def _llm(self: InteractionAgentRuntime, system_prompt: str, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        calls.append(1)
        if len(calls) == 1:
            during_first_call()
            arguments = '{"agent_id": "a1", "instructions": "Send Alice the updated documents."}'
            call = {"id": "c1", "type": "function", "function": {"name": "send_message_to_agent", "arguments": arguments}}
            return {"choices": [{"message": {"content": "", "tool_calls": [call]}}]}
        results.extend(m["content"] for m in messages if m["role"] == "tool")
        return {"choices": [{"message": {"content": "Done."}}]}

    monkeypatch.setattr(InteractionAgentRuntime, "_make_llm_call", _llm)
    return results


def test_runtime_user_turn_stays_gated_when_another_turn_logs_an_agent_message(
    monkeypatch: pytest.MonkeyPatch, world: dict, executed: List[str]
) -> None:
    install(world, 25, "none")  # dev case B01: two Alices
    log = get_conversation_log()
    results = _scripted(monkeypatch, lambda: log.record_agent_message("Reminder sent."))

    asyncio.run(InteractionAgentRuntime().execute("Email Alice the updated documents."))
    assert len(results) == 1 and "AMBIGUOUS: several agents match" in results[0]
    assert executed == []


def test_runtime_agent_turn_is_not_gated(monkeypatch: pytest.MonkeyPatch, world: dict, executed: List[str]) -> None:
    install(world, 25, "none")
    _turn("Email Alice the updated documents.")  # agent turns run in tasks copied from a user turn
    results = _scripted(monkeypatch, lambda: None)

    async def _run() -> None:
        await InteractionAgentRuntime().handle_agent_message("Alice Chen asked for the documents again.")
        for _ in range(3):
            await asyncio.sleep(0)  # let the dispatched task run

    asyncio.run(_run())
    assert len(results) == 1 and "AMBIGUOUS" not in results[0]
    assert len(executed) == 1
