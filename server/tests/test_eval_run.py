"""Tests for the eval runner (evals/routing/run.py, harness.py): offline, with a scripted model."""

from __future__ import annotations

import asyncio
import copy
import functools
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List

import httpx
import pytest

from evals.routing import harness
from evals.routing import run as run_module
from evals.routing import score
from evals.routing.cases import Case
from server.agents.interaction_agent import tools as ia_tools
from server.config import get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs
from test_eval_world import _WORLD

_USAGE = {"prompt_tokens": 1000, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 800}, "cost": 0.002}


def _case(message: str = "Move my dentist cleaning to Friday", **fields: Any) -> Case:
    values = dict(id="c1", group="H", split="dev", message=message, history_variant="none", irreversible=False,
                  gold={"route": "a2"}, must_mention=[], must_not_mention=[])
    values.update(fields)
    return Case(**values)


def _tool_turn(*calls: tuple) -> Dict[str, Any]:
    tool_calls = [{"id": f"call{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
                  for i, (name, args) in enumerate(calls)]
    return {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": tool_calls}}], "usage": _USAGE}


def _text_turn(text: str) -> Dict[str, Any]:
    return {"choices": [{"message": {"role": "assistant", "content": text}}], "usage": _USAGE}


class _ScriptedModel:
    """Stands in for OpenRouter: returns the scripted responses in order and fails if asked for more."""

    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses)
        self.scripted = len(responses)
        self.payloads: List[Dict[str, Any]] = []

    async def __call__(self, payload: Dict[str, Any], api_key: str) -> Dict[str, Any]:
        self.payloads.append(payload)
        response = self.responses.pop(0)  # IndexError: the model was called more often than scripted
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(get_settings(), "routing_design", "D0")  # as if server had started with ROUTING_DESIGN=D0
    monkeypatch.setattr(get_settings(), "user_identities_raw", ",".join(_WORLD["user"]["identities"]))
    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    yield
    get_agent_roster().clear()
    get_execution_agent_logs().clear_all()
    get_conversation_log().clear()


def _run(monkeypatch: pytest.MonkeyPatch, model: _ScriptedModel, case: Case, size: int = 3) -> Dict[str, Any]:
    monkeypatch.setattr(harness, "post_chat_completion", model)
    result = harness.run_case(copy.deepcopy(_WORLD), case, size, "test/model")
    # The runtime turns an extra call's error into an error result; fail the test instead.
    assert len(model.payloads) <= model.scripted, "the model was called after the decision"
    return result


# --- run_case ----------------------------------------------------------------


def test_reusing_an_agent_records_its_id_after_one_model_call(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(("send_message_to_agent", {"agent_name": "Dentist appointment", "instructions": "Move it"})))
    result = _run(monkeypatch, model, _case())

    assert result["dispatches"] == [{"agent_id": "a2", "created": False}]
    assert result["llm_calls"] == 1 and len(model.payloads) == 1 and result["error"] is None
    # The request reached the agent's log, but no execution agent ran (it would log a response).
    assert list(get_execution_agent_logs().iter_entries("Dentist appointment"))[-1][::2] == ("agent_request", "Move it")
    assert "execute_agent" not in vars(ia_tools._EXECUTION_BATCH_MANAGER)  # the stub is removed again


def test_a_new_agent_name_is_recorded_as_created(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(("send_message_to_agent", {"agent_name": "Gym membership", "instructions": "Cancel"})))
    assert _run(monkeypatch, model, _case())["dispatches"] == [{"agent_id": "a4", "created": True}]


def test_asking_the_user_records_the_question(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(("send_message_to_user", {"message": "Which Alice do you mean?"})))
    result = _run(monkeypatch, model, _case())

    assert result["dispatches"] == [] and result["reply"] == "Which Alice do you mean?"
    assert result["llm_calls"] == 1


def test_a_plain_text_reply_is_what_the_user_sees(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run(monkeypatch, _ScriptedModel(_text_turn("Done.")), _case())
    assert result["dispatches"] == [] and result["reply"] == "Done." and result["llm_calls"] == 1


def test_every_call_in_the_deciding_turn_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(
        ("send_message_to_agent", {"agent_name": "Dentist appointment", "instructions": "Move it"}),
        ("send_message_to_agent", {"agent_name": "Gym membership", "instructions": "Cancel"}),
    ))
    result = _run(monkeypatch, model, _case())

    assert result["dispatches"] == [{"agent_id": "a2", "created": False}, {"agent_id": "a4", "created": True}]
    assert result["llm_calls"] == 1


def test_a_failed_decision_call_lets_the_agent_try_again(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(
        _tool_turn(("send_message_to_agent", {"agent_name": "Dentist appointment"})),  # no instructions: an error
        _tool_turn(("send_message_to_agent", {"agent_name": "Dentist appointment", "instructions": "Move it"})),
    )
    result = _run(monkeypatch, model, _case())

    assert result["llm_calls"] == 2
    assert [(call["turn"], call["success"]) for call in result["tool_calls"]] == [(1, False), (2, True)]
    assert result["dispatches"] == [{"agent_id": "a2", "created": False}]


def test_a_note_to_the_user_does_not_decide(monkeypatch: pytest.MonkeyPatch) -> None:
    # The prompt says to tell the user before delegating; some models do that in a turn of its own.
    model = _ScriptedModel(
        _tool_turn(("send_message_to_user", {"message": "On it, moving your appointment."})),
        _tool_turn(("send_message_to_agent", {"agent_name": "Dentist appointment", "instructions": "Move it"})),
    )
    result = _run(monkeypatch, model, _case())

    assert result["llm_calls"] == 2 and result["dispatches"] == [{"agent_id": "a2", "created": False}]
    assert score.outcome({**result, "gold": {"route": "a2"}}) == "correct_route"


def test_a_note_followed_by_nothing_is_still_missed(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(("send_message_to_user", {"message": "It's at 3 pm."})), _text_turn(""))
    result = _run(monkeypatch, model, _case())

    assert result["llm_calls"] == 2 and result["dispatches"] == [] and result["reply"] == "It's at 3 pm."
    assert score.outcome({**result, "gold": {"route": "a2"}}) == "missed"


def test_a_note_beside_a_refused_dispatch_lets_the_agent_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    # As after a D3 gate refusal: the old rule took the note as the answer.
    model = _ScriptedModel(
        _tool_turn(("send_message_to_user", {"message": "On it."}),
                   ("send_message_to_agent", {"agent_name": "Dentist appointment"})),  # no instructions: an error
        _tool_turn(("send_message_to_user", {"message": "Which appointment do you mean?"})),
    )
    result = _run(monkeypatch, model, _case())
    assert result["llm_calls"] == 2 and result["reply"] == "Which appointment do you mean?"


def test_a_turn_with_only_failed_calls_is_not_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(
        _tool_turn(("send_message_to_agent", {"agent_name": "Dentist appointment"})),  # no instructions: an error
        _tool_turn(("send_message_to_user", {"message": "On it."})),
        _tool_turn(("send_message_to_agent", {"agent_name": "Dentist appointment", "instructions": "Move it"})),
    )
    result = _run(monkeypatch, model, _case())
    assert result["llm_calls"] == 3 and result["dispatches"] == [{"agent_id": "a2", "created": False}]


def test_a_note_beside_a_search_is_not_the_first_note(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", "D2")
    model = _ScriptedModel(
        _tool_turn(("send_message_to_user", {"message": "Checking."}), ("search_agents", {"query": "dentist"})),
        _tool_turn(("send_message_to_user", {"message": "On it."})),
        _tool_turn(("send_message_to_agent", {"agent_id": "a2", "instructions": "Move it"})),
    )
    result = _run(monkeypatch, model, _case())
    assert result["llm_calls"] == 3 and result["dispatches"] == [{"agent_id": "a2", "created": False}]


def test_a_second_note_decides_so_a_note_loop_is_missed_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(("send_message_to_user", {"message": "Checking now."})),
                           _tool_turn(("send_message_to_user", {"message": "Still checking."})))
    result = _run(monkeypatch, model, _case())  # fails if the model is called a third time

    assert result["llm_calls"] == 2 and result["error"] is None and result["reply"] == "Still checking."
    assert score.outcome({**result, "gold": {"route": "a2"}}) == "missed"


def test_a_note_alongside_a_dispatch_decides_in_one_call(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_tool_turn(
        ("send_message_to_user", {"message": "On it."}),
        ("send_message_to_agent", {"agent_name": "Dentist appointment", "instructions": "Move it"}),
    ))
    result = _run(monkeypatch, model, _case())
    assert result["llm_calls"] == 1 and result["dispatches"] == [{"agent_id": "a2", "created": False}]


def test_create_agent_decides_and_is_recorded_as_created(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", "D2")
    model = _ScriptedModel(_tool_turn(("create_agent", {"name": "Gym membership", "instructions": "Cancel", "reason": "new"})))
    result = _run(monkeypatch, model, _case())

    assert result["dispatches"] == [{"agent_id": "a4", "created": True}] and result["llm_calls"] == 1


def test_a_reply_alongside_a_search_does_not_decide(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", "D2")
    model = _ScriptedModel(
        _tool_turn(("send_message_to_user", {"message": "On it, checking."}), ("search_agents", {"query": "dentist"})),
        _tool_turn(("send_message_to_agent", {"agent_id": "a2", "instructions": "Move it"})),
    )
    result = _run(monkeypatch, model, _case())

    assert result["llm_calls"] == 2 and result["dispatches"] == [{"agent_id": "a2", "created": False}]


def test_asking_after_a_search_is_the_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", "D2")
    model = _ScriptedModel(
        _tool_turn(("send_message_to_user", {"message": "Checking."}), ("search_agents", {})),  # a failed search
        _tool_turn(("send_message_to_user", {"message": "Which Alice do you mean?"})),
    )
    result = _run(monkeypatch, model, _case())

    assert result["llm_calls"] == 2 and result["dispatches"] == []
    assert result["reply"] == "Which Alice do you mean?"


def test_a_dispatch_alongside_a_search_does_not_decide(monkeypatch: pytest.MonkeyPatch) -> None:
    # One task sent, an owner sought for a second: the create in the next turn must be seen.
    monkeypatch.setattr(get_settings(), "routing_design", "D2")
    model = _ScriptedModel(
        _tool_turn(("send_message_to_agent", {"agent_id": "a2", "instructions": "Move it"}),
                   ("search_agents", {"query": "gym"})),
        _tool_turn(("create_agent", {"name": "Gym membership", "instructions": "Cancel", "reason": "new"})),
    )
    result = _run(monkeypatch, model, _case())

    assert result["llm_calls"] == 2
    assert result["dispatches"] == [{"agent_id": "a2", "created": False}, {"agent_id": "a4", "created": True}]


def test_unknown_agent_lets_the_agent_try_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", "D2")
    model = _ScriptedModel(
        _tool_turn(("send_message_to_agent", {"agent_name": "Gym membership", "instructions": "Cancel"})),
        _tool_turn(("create_agent", {"name": "Gym membership", "instructions": "Cancel", "reason": "new"})),
    )
    result = _run(monkeypatch, model, _case())

    first = result["tool_calls"][0]
    assert not first["success"] and first["result"]["error"].startswith("UNKNOWN_AGENT")
    assert result["llm_calls"] == 2 and result["dispatches"] == [{"agent_id": "a4", "created": True}]


def test_usage_and_the_request_shape_are_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _ScriptedModel(_text_turn("Done."))
    result = _run(monkeypatch, model, _case())

    assert (result["prompt_tokens"], result["cached_tokens"], result["completion_tokens"]) == (1000, 800, 20)
    assert result["cost_usd"] == 0.002 and result["latency_s"] >= 0
    payload = model.payloads[0]
    assert payload["model"] == "test/model" and payload["tools"] == ia_tools.get_tool_schemas()
    assert payload["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert "Move my dentist cleaning to Friday" in payload["messages"][1]["content"]


def test_missing_costs_are_counted_not_crashed_on(monkeypatch: pytest.MonkeyPatch) -> None:
    turn = _text_turn("Done.")
    turn["usage"] = {"prompt_tokens": None, "cost": None}
    result = _run(monkeypatch, _ScriptedModel(turn), _case())
    assert (result["cost_usd"], result["prompt_tokens"], result["calls_without_cost"]) == (0, 0, 1)


def test_a_failing_model_call_is_an_error_record(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run(monkeypatch, _ScriptedModel(RuntimeError("OpenRouter is down")), _case())
    assert result["error"] == "OpenRouter is down" and result["dispatches"] == [] and result["llm_calls"] == 0


# --- D3: gate results and transport errors -----------------------------------


@pytest.fixture
def d3(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in (("routing_design", "D3"), ("route_min_score", 0.5), ("ambiguity_margin", 0.15)):
        monkeypatch.setattr(get_settings(), name, value)


def test_an_ambiguous_refusal_is_recorded_and_the_agent_asks(monkeypatch: pytest.MonkeyPatch, d3: None) -> None:
    model = _ScriptedModel(  # a1 Alice Chen and a3 Alice Moreau both match "Alice"
        _tool_turn(("send_message_to_agent", {"agent_id": "a1", "instructions": "Email Alice the documents"})),
        _tool_turn(("send_message_to_user", {"message": "Which Alice do you mean?"})),
    )
    result = _run(monkeypatch, model, _case("Email Alice the documents", gold={"ask": ["a1", "a3"]}))

    assert result["gate"] == [{"tool": "send_message_to_agent", "code": "AMBIGUOUS"}]
    assert result["llm_calls"] == 2 and result["dispatches"] == [] and result["reply"] == "Which Alice do you mean?"


def test_an_exists_refusal_and_its_override_are_recorded(monkeypatch: pytest.MonkeyPatch, d3: None) -> None:
    create = {"name": "Quote follow-up", "instructions": "Follow up", "reason": "new"}
    model = _ScriptedModel(
        _tool_turn(("create_agent", create)),
        _tool_turn(("create_agent", {**create, "confirmed_new": True})),
    )
    result = _run(monkeypatch, model, _case("Follow up with alice@chensbistro.example on the quote"))

    assert result["gate"] == [{"tool": "create_agent", "code": "EXISTS"}, {"tool": "create_agent", "code": "OVERRIDE"}]
    assert result["dispatches"] == [{"agent_id": "a4", "created": True}]


def test_confirmed_new_without_an_exists_refusal_is_no_override(monkeypatch: pytest.MonkeyPatch, d3: None) -> None:
    create = {"name": "Gym membership", "instructions": "Cancel", "reason": "new", "confirmed_new": True}
    result = _run(monkeypatch, _ScriptedModel(_tool_turn(("create_agent", create))), _case("Cancel my gym membership"))
    assert result["gate"] == [] and result["dispatches"] == [{"agent_id": "a4", "created": True}]


def test_a_name_clash_is_not_a_gate_result(monkeypatch: pytest.MonkeyPatch, d3: None) -> None:
    model = _ScriptedModel(
        _tool_turn(("create_agent", {"name": "Dentist appointment", "instructions": "Move it", "reason": "new"})),
        _tool_turn(("send_message_to_agent", {"agent_id": "a2", "instructions": "Move it"})),
    )
    result = _run(monkeypatch, model, _case())
    assert result["tool_calls"][0]["result"]["error"].startswith("EXISTS: a2")
    assert result["gate"] == [] and result["dispatches"] == [{"agent_id": "a2", "created": False}]


def _status_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://openrouter.test")
    return httpx.HTTPStatusError(str(status), request=request, response=httpx.Response(status, request=request))


@pytest.mark.parametrize("error, transport", [
    (httpx.ConnectError("down"), True), (_status_error(503), True), (_status_error(429), True),
    (_status_error(401), False), (RuntimeError("bad payload"), False),
])
def test_transport_errors_are_flagged(monkeypatch: pytest.MonkeyPatch, error: Exception, transport: bool) -> None:
    result = _run(monkeypatch, _ScriptedModel(error), _case())
    assert result["error"] and result["transport_error"] is transport


def test_a_successful_decision_is_not_a_transport_error(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run(monkeypatch, _ScriptedModel(_text_turn("Done.")), _case())
    assert result["transport_error"] is False and result["gate"] == []


# --- post_chat_completion ----------------------------------------------------


def _post_with(monkeypatch: pytest.MonkeyPatch, replies: List[Any]) -> List[httpx.Request]:
    requests: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(reply, json={"choices": [], "status": reply})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(harness.httpx, "AsyncClient", functools.partial(real_client, transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(harness, "_RETRY_DELAYS", (0, 0, 0))
    return requests


@pytest.mark.parametrize(
    "replies, calls",
    [([200], 1), ([429, 503, 200], 3), ([httpx.ConnectError("down"), 200], 2)],
)
def test_post_retries_rate_limits_server_errors_and_network_errors(monkeypatch: pytest.MonkeyPatch, replies, calls) -> None:
    requests = _post_with(monkeypatch, replies)

    assert asyncio.run(harness.post_chat_completion({"model": "m"}, "key"))["status"] == 200
    assert len(requests) == calls and requests[0].headers["Authorization"] == "Bearer key"


@pytest.mark.parametrize("replies, calls", [([400], 1), ([503] * 4, 4)])
def test_post_gives_up_on_client_errors_and_after_the_last_retry(monkeypatch: pytest.MonkeyPatch, replies, calls) -> None:
    requests = _post_with(monkeypatch, replies)

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(harness.post_chat_completion({"model": "m"}, "key"))
    assert len(requests) == calls


# --- estimate and prices -----------------------------------------------------


@pytest.mark.parametrize("design, calls", [("D0", 1.2), ("D1", 1.2), ("D2", 1.2), ("D3", 1.2)])
def test_estimate_grows_with_the_roster_and_follows_the_formula(monkeypatch: pytest.MonkeyPatch, design: str, calls: float) -> None:
    monkeypatch.setattr(get_settings(), "routing_design", design)
    cases = [_case(), _case(id="c2", message="Send it")]
    estimate = harness.estimate_cost(copy.deepcopy(_WORLD), cases, [3, 40], 2, (1e-6, 5e-6))

    assert estimate[40]["prompt_tokens"] > estimate[3]["prompt_tokens"] > 1000  # system prompt + tools at least
    row = estimate[3]
    assert row["decisions"] == 4 and row["calls_per_decision"] == calls
    assert row["cost_usd"] == pytest.approx((row["prompt_tokens"] * 1e-6 + 300 * 5e-6) * calls * 4, rel=1e-3)


def test_fetch_prices_reads_the_model_list_and_tolerates_network_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    listing = {"data": [{"id": "test/model", "pricing": {"prompt": "0.000001", "completion": "0.000005"}},
                        {"id": "test/unpriced"}]}
    request = httpx.Request("GET", "https://openrouter.ai/api/v1/models")
    monkeypatch.setattr(harness.httpx, "get", lambda *a, **k: httpx.Response(200, json=listing, request=request))
    assert harness.fetch_prices("test/model") == (1e-6, 5e-6)
    assert harness.fetch_prices("test/unpriced") is None

    def offline(*args: Any, **kwargs: Any) -> None:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(harness.httpx, "get", offline)
    assert harness.fetch_prices("test/model") is None


def test_prices_come_from_the_flags_or_the_model_list() -> None:
    args = run_module.parse_args(["--design", "D0", "--split", "dev", "--price-in", "1", "--price-out", "5"])
    assert run_module.resolve_prices(args, fetch=None) == (1e-6, 5e-6)

    args = run_module.parse_args(["--design", "D0", "--split", "dev"])
    assert run_module.resolve_prices(args, fetch=lambda model: (2e-6, 4e-6)) == (2e-6, 4e-6)
    with pytest.raises(SystemExit, match="pass --price-in"):
        run_module.resolve_prices(args, fetch=lambda model: None)


# --- run.py ------------------------------------------------------------------


@pytest.mark.parametrize("tags, status, allowed", [("frozen-test", "", True), ("", "", False), ("frozen-test", " M x.py", False)])
def test_the_test_split_runs_only_on_a_clean_frozen_commit(monkeypatch: pytest.MonkeyPatch, tags, status, allowed) -> None:
    calls: List[tuple] = []
    monkeypatch.setattr(run_module, "_git", lambda *args: calls.append(args) or (tags if args[0] == "tag" else status))
    if allowed:
        run_module.require_frozen_commit()
    else:
        with pytest.raises(SystemExit, match="frozen-test"):
            run_module.require_frozen_commit()
    # Each design's run writes SPEND.md and results/, so those must not count as changes.
    (status_call,) = [args for args in calls if args[0] == "status"]
    assert ":(top,exclude)evals/routing/SPEND.md" in status_call and ":(top,exclude)evals/routing/results" in status_call


def test_each_test_split_needs_its_own_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_module, "_git", lambda *args: "frozen-test" if args[0] == "tag" else "")
    run_module.require_frozen_commit("test")
    with pytest.raises(SystemExit, match="'frozen-test2'"):
        run_module.require_frozen_commit("test2")  # the first set's tag doesn't open the second
    with pytest.raises(SystemExit, match="frozen-test2"):
        run_module.main(["--design", "D0", "--split", "test2", "--dry-run"])


def test_importing_the_entry_point_does_not_import_server() -> None:
    code = "import sys, evals.routing.run; print('server' in sys.modules)"
    repo = Path(__file__).resolve().parents[2]
    output = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=repo, check=True).stdout
    assert output.strip() == "False"


@pytest.fixture
def eval_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """World, cases and output paths in tmp_path; the environment main() changes is restored."""
    (tmp_path / "world.json").write_text(json.dumps(_WORLD), encoding="utf-8")
    cases = [_case(), _case(id="c2", message="Send it"), _case(id="t1", split="test")]
    (tmp_path / "cases.jsonl").write_text("\n".join(json.dumps(vars(c)) for c in cases) + "\n", encoding="utf-8")
    for name, path in [("WORLD_PATH", "world.json"), ("CASES_PATH", "cases.jsonl"), ("RUNS_DIR", "runs"), ("SPEND_PATH", "SPEND.md")]:
        monkeypatch.setattr(run_module, name, tmp_path / path)
    monkeypatch.setenv("OPENPOKE_DATA_DIR", os.environ["OPENPOKE_DATA_DIR"])
    monkeypatch.delenv("USER_IDENTITIES", raising=False)
    monkeypatch.setenv("ROUTING_DESIGN", "D0")  # recorded, so main()'s change is undone
    return tmp_path


_ARGS = ["--design", "D0", "--split", "dev", "--sizes", "3,40", "--price-in", "1", "--price-out", "5"]


def test_main_refuses_a_design_server_was_not_started_with(eval_files: Path) -> None:
    # In this process server was imported long ago, with D0: main() can no longer switch it.
    with pytest.raises(SystemExit, match="server runs routing design D0, not --design D2"):
        run_module.main(["--design", "D2", *_ARGS[2:], "--dry-run"])
    assert os.environ["ROUTING_DESIGN"] == "D2"


def test_main_sets_the_design_before_server_is_imported(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[2]
    code = ("from evals.routing.run import main; "
            "raise SystemExit(main(['--design', 'D2', '--split', 'dev', '--sizes', '25', "
            "'--price-in', '1', '--price-out', '5', '--max-cost', '1000', '--dry-run']))")
    env = {**os.environ, "OPENPOKE_DATA_DIR": str(tmp_path), "ROUTING_DESIGN": "D0"}  # main() overrides it
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=repo, env=env, timeout=120)
    assert done.returncode == 0, done.stderr
    assert "total estimate" in done.stdout


def test_main_refuses_a_split_without_cases(eval_files: Path) -> None:
    (eval_files / "cases.jsonl").write_text(json.dumps(vars(_case(split="test"))) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="no dev cases"):
        run_module.main(_ARGS)


def test_main_refuses_over_budget_and_stops_after_a_dry_run(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    model = _ScriptedModel()  # any call fails
    monkeypatch.setattr(harness, "post_chat_completion", model)

    assert run_module.main(_ARGS + ["--max-cost", "0"]) == 1
    assert run_module.main(_ARGS + ["--dry-run"]) == 0
    assert model.payloads == [] and not (eval_files / "runs").exists()


def test_main_runs_every_case_size_and_repeat_and_records_spend(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    monkeypatch.setattr(harness, "post_chat_completion", _ScriptedModel(*[_text_turn("Done.") for _ in range(8)]))

    assert run_module.main(_ARGS + ["--repeats", "2"]) == 0

    (run_dir,) = (eval_files / "runs").iterdir()
    decisions = [json.loads(line) for line in (run_dir / "decisions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(d["size"], d["case_id"], d["repeat"]) for d in decisions] == [
        (size, case, repeat) for size in (3, 40) for case in ("c1", "c2") for repeat in (0, 1)
    ]  # dev cases only
    assert decisions[0]["gold"] == {"route": "a2"} and decisions[0]["irreversible"] is False
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert meta["decisions"] == 8 and meta["actual_cost_usd"] == pytest.approx(0.016) and meta["status"] == "complete"
    assert meta["cases_sha256"] and meta["world_sha256"] and meta["seed"] == 0
    report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))  # scored at the end of the run
    assert [row["size"] for row in report["summary"]] == [3, 40] and (run_dir / "report.md").exists()
    assert (eval_files / "SPEND.md").read_text(encoding="utf-8").splitlines()[-1].endswith("| 8 | " + f"{meta['estimate_usd']:.2f} | 0.0160 |")


def test_main_stops_when_the_first_decision_fails(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    monkeypatch.setattr(harness, "post_chat_completion", _ScriptedModel(RuntimeError("401 bad key")))

    with pytest.raises(SystemExit, match="First decision failed"):
        run_module.main(_ARGS)
    (run_dir,) = (eval_files / "runs").iterdir()
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert (meta["decisions"], meta["status"]) == (1, "aborted")
    assert meta["run_id"] in (eval_files / "SPEND.md").read_text(encoding="utf-8")


def test_main_stops_when_actual_spend_passes_the_cap(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    expensive = _text_turn("Done.")
    expensive["usage"] = {**_USAGE, "cost": 1.0}
    monkeypatch.setattr(harness, "post_chat_completion", _ScriptedModel(expensive))

    with pytest.raises(SystemExit, match="passed --max-cost"):
        run_module.main(_ARGS + ["--max-cost", "0.5"])  # the estimate is far below 0.5


def test_main_stops_after_ten_transport_errors_in_a_row(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    down = [httpx.ConnectError("down") for _ in range(10)]
    script = [_text_turn("Done."), *down[:5], RuntimeError("bad payload"), *down]  # the other error resets the count
    monkeypatch.setattr(harness, "post_chat_completion", _ScriptedModel(*script))

    with pytest.raises(SystemExit, match="10 transport errors in a row"):
        run_module.main(_ARGS + ["--repeats", "5"])
    (run_dir,) = (eval_files / "runs").iterdir()
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert (meta["decisions"], meta["status"]) == (17, "aborted")


def test_main_records_the_d3_thresholds(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    monkeypatch.setattr(get_settings(), "route_min_score", 0.6)
    monkeypatch.setattr(harness, "post_chat_completion", _ScriptedModel(*[_text_turn("Done.") for _ in range(4)]))
    assert run_module.main(_ARGS) == 0
    (run_dir,) = (eval_files / "runs").iterdir()
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert meta["thresholds"]["route_min_score"] == 0.6 and set(meta["thresholds"]) == {
        "route_min_score", "ambiguity_margin", "name_match_threshold", "route_context_tiebreak"}


def test_main_needs_an_api_key_for_a_live_run(monkeypatch: pytest.MonkeyPatch, eval_files: Path) -> None:
    monkeypatch.setattr(get_settings(), "openrouter_api_key", None)
    with pytest.raises(SystemExit, match="OPENROUTER_API_KEY"):
        run_module.main(_ARGS)
