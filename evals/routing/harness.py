"""Eval harness: run one case through the real interaction agent and record its decision.

Imports `server`, so the entry point (run.py) sets OPENPOKE_DATA_DIR and
USER_IDENTITIES first. Nothing in server/ is changed: the runtime's two hooks
are overridden, and execution agents are stubbed at the batch manager, after
send_message_to_agent has done its real work (roster, request log).
"""

from __future__ import annotations

import asyncio
import json
import time
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Dict, Iterator, List, Optional, Tuple

import httpx

from server.agents.interaction_agent import tools as ia_tools
from server.agents.interaction_agent.agent import build_system_prompt, prepare_message_with_history
from server.agents.interaction_agent.runtime import InteractionAgentRuntime
from server.config import get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster

from .cases import Case
from .world import World, install

OPENROUTER_URL = "https://openrouter.ai/api/v1"
# A successful call to one of these is the turn's decision; the next model call is skipped.
# Exception (D2): a turn that called search_agents (even a failed search) never decides, since the
# agent is still looking: it may have sent one task and be looking for the owner of another. Nor
# does a turn whose only decision calls are send_message_to_user notes without a "?" (see _decided).
DECISION_TOOLS = ("send_message_to_agent", "create_agent", "send_message_to_user", "send_draft", "wait")
_DISPATCH_TOOLS = ("send_message_to_agent", "create_agent")
_RETRY_DELAYS = (2.0, 4.0, 8.0)
_RETRY_STATUSES = (429, 500, 502, 503, 504)
# Estimate inputs: no cache discount, and most decisions take one call. Not a bound: a
# decision can take up to 8 calls, so run.py also stops when actual spend passes --max-cost.
_CHARS_PER_TOKEN = 3.5
# Dev runs measured 1.00 (D0, D1), 1.11-1.12 (D2, with search_agents) and 1.08-1.10 (D3); per design so a
# design that retries more (D3's gate) can differ.
_CALLS_PER_DECISION = {"D0": 1.2, "D1": 1.2, "D2": 1.2, "D3": 1.2}
_OUTPUT_TOKENS = 300
_GATE_CODES = ("AMBIGUOUS", "REDIRECT", "EXISTS")
_NO_TOOL_CALLS = {"choices": [{"message": {"role": "assistant", "content": ""}}]}


def _note_turn(turn: List[Dict[str, Any]]) -> bool:
    """Whether a turn without search_agents had only send_message_to_user notes (no "?") as decision calls."""
    decisions = [c for c in turn if c["success"] and c["name"] in DECISION_TOOLS]
    return bool(decisions) and not any(c["name"] == "search_agents" for c in turn) and all(
        c["name"] == "send_message_to_user" and "?" not in str(c["arguments"].get("message") or "") for c in decisions)


class EvalRuntime(InteractionAgentRuntime):
    """The real interaction agent, stopped after its first decision, recording usage and tool calls."""

    def __init__(self, model: str) -> None:
        super().__init__()
        self.model = model
        self.llm_calls: List[Dict[str, Any]] = []
        self.tool_calls: List[Dict[str, Any]] = []
        self.transport_error = False  # the provider or network failed, after the retries

    async def _make_llm_call(self, system_prompt: str, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
        if self._decided():
            return _NO_TOOL_CALLS  # ends the loop without another model call
        payload = {
            "model": self.model,
            "stream": False,
            # A cache breakpoint on the system prompt (tools and system are the static prefix).
            "messages": [
                {"role": "system", "content": [{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}]},
                *messages,
            ],
            "tools": self.tool_schemas,
        }
        started = time.monotonic()
        try:
            response = await post_chat_completion(payload, self.api_key)
        except httpx.HTTPError as exc:
            status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            self.transport_error = isinstance(exc, httpx.TransportError) or status in _RETRY_STATUSES
            raise
        self.llm_calls.append({"latency_s": round(time.monotonic() - started, 3), "usage": response.get("usage") or {}})
        return response

    def _execute_tool(self, tool_call: Any) -> Any:
        result = super()._execute_tool(tool_call)
        # A refused call keeps its payload (the D3 gate's AMBIGUOUS / REDIRECT / EXISTS text).
        self.tool_calls.append({
            "turn": len(self.llm_calls), "name": tool_call.name, "arguments": tool_call.arguments,
            "success": result.success, "result": result.payload,
        })
        return result

    def _decided(self) -> bool:
        """Whether the last turn decided. A failed call (bad arguments, UNKNOWN_AGENT, a D3
        gate refusal) leaves the agent free to try again."""
        turn = self._turn(len(self.llm_calls))
        if any(c["name"] == "search_agents" for c in turn):
            return False
        # A note to the user without a question (the prompt says to tell the user before
        # delegating) doesn't decide: the agent may delegate in its next turn. A second
        # note-only turn does, so a model that only sends notes ends "missed", not at the
        # runtime's iteration limit (an error, left out of mean cost).
        if _note_turn(turn):
            return any(_note_turn(self._turn(t)) for t in range(1, len(self.llm_calls)))
        return any(c["success"] and c["name"] in DECISION_TOOLS for c in turn)

    def _turn(self, number: int) -> List[Dict[str, Any]]:
        return [c for c in self.tool_calls if c["turn"] == number]


async def post_chat_completion(payload: Dict[str, Any], api_key: str) -> Dict[str, Any]:
    """POST to OpenRouter, retrying 429, 5xx and network errors with backoff; other errors raise."""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=60.0) as client:
        for delay in (*_RETRY_DELAYS, None):  # None: the last attempt, whose errors propagate
            try:
                response = await client.post(f"{OPENROUTER_URL}/chat/completions", headers=headers, json=payload)
                if delay is None or response.status_code not in _RETRY_STATUSES:
                    break
            except httpx.TransportError:
                if delay is None:
                    raise
            await asyncio.sleep(delay)
        response.raise_for_status()
        return response.json()


def run_case(world: World, case: Case, size: int, model: str) -> Dict[str, Any]:
    """Install the case's world state, run its message, and return what the agent did."""
    install(world, size, case.history_variant)
    runtime = EvalRuntime(model)
    with _no_execution_agents():
        result = asyncio.run(runtime.execute(case.message))
    usage = [call["usage"] for call in runtime.llm_calls]
    return {
        "dispatches": _dispatches(runtime.tool_calls),
        "reply": result.response,  # what the user sees: the last send_message_to_user, or the final text
        "tool_calls": runtime.tool_calls,
        "gate": _gate_results(runtime.tool_calls),
        "error": result.error,
        "transport_error": runtime.transport_error,
        "llm_calls": len(runtime.llm_calls),
        "prompt_tokens": sum(u.get("prompt_tokens") or 0 for u in usage),
        "cached_tokens": sum((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0 for u in usage),
        "completion_tokens": sum(u.get("completion_tokens") or 0 for u in usage),
        "cost_usd": sum(u.get("cost") or 0 for u in usage),
        "calls_without_cost": sum(u.get("cost") is None for u in usage),  # spend would be under-reported
        "latency_s": round(sum(call["latency_s"] for call in runtime.llm_calls), 3),
    }


def estimate_cost(world: World, cases: List[Case], sizes: List[int], repeats: int, prices: Tuple[float, float]) -> Dict[int, Dict[str, float]]:
    """Estimated cost per size from the real rendered prompts (one install per size and history)."""
    price_in, price_out = prices
    calls_per_decision = _CALLS_PER_DECISION[get_settings().routing_design]
    tools_chars = len(json.dumps(ia_tools.get_tool_schemas()))
    per_size: Dict[int, Dict[str, float]] = {}
    for size in sizes:
        chars: Dict[str, int] = {}
        for history in sorted({case.history_variant for case in cases}):
            install(world, size, history)
            # The conversation log's transcript: the runtime may use the working-memory
            # rendering instead, which has the same entries.
            rendered = prepare_message_with_history("", get_conversation_log().load_transcript())[0]["content"]
            chars[history] = len(build_system_prompt()) + tools_chars + len(rendered)
        prompt_tokens = sum((chars[c.history_variant] + len(c.message)) / _CHARS_PER_TOKEN for c in cases) / len(cases)
        per_call = prompt_tokens * price_in + _OUTPUT_TOKENS * price_out
        per_size[size] = {
            "prompt_tokens": round(prompt_tokens),
            "decisions": len(cases) * repeats,
            "calls_per_decision": calls_per_decision,
            "cost_usd": per_call * calls_per_decision * len(cases) * repeats,
        }
    return per_size


def fetch_prices(model: str) -> Optional[Tuple[float, float]]:
    """USD per prompt and completion token from OpenRouter's public model list, or None if not listed."""
    try:
        response = httpx.get(f"{OPENROUTER_URL}/models", timeout=30.0)
        response.raise_for_status()
    except httpx.HTTPError:
        return None
    for entry in response.json().get("data", []):
        pricing = entry.get("pricing") or {}
        if entry.get("id") == model and "prompt" in pricing and "completion" in pricing:
            return float(pricing["prompt"]), float(pricing["completion"])
    return None


def _dispatches(tool_calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Agent id and create/reuse for each successful send_message_to_agent or create_agent, in order."""
    dispatches = []
    for call in tool_calls:
        if call["name"] in _DISPATCH_TOOLS and call["success"]:
            record = get_agent_roster().find_agent(call["result"]["agent_name"])
            dispatches.append({
                "agent_id": record["id"] if record else None,
                "created": call["result"]["new_agent_created"],
            })
    return dispatches


def _gate_results(tool_calls: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """The D3 gate's refusals in order, and a create_agent that overrode an EXISTS with confirmed_new."""
    results: List[Dict[str, str]] = []
    for call in tool_calls:
        error = str((call["result"] or {}).get("error", "")) if not call["success"] else ""
        code = error.split(":", 1)[0]
        if code in _GATE_CODES and "already uses this name" not in error:  # D2's name clash isn't the gate
            results.append({"tool": call["name"], "code": code})
        elif call["success"] and call["name"] == "create_agent" and call["arguments"].get("confirmed_new") is True:
            if any(r["code"] == "EXISTS" for r in results):
                results.append({"tool": call["name"], "code": "OVERRIDE"})
    return results


@contextmanager
def _no_execution_agents() -> Iterator[None]:
    """Dispatches reach the batch manager, which returns at once instead of running an agent."""

    async def _skip(agent_name: str, instructions: str, request_id: Optional[str] = None) -> Any:
        return SimpleNamespace(success=True)

    manager = ia_tools._EXECUTION_BATCH_MANAGER
    manager.execute_agent = _skip
    try:
        yield
    finally:
        del manager.execute_agent  # the class method again


__all__ = ["DECISION_TOOLS", "EvalRuntime", "estimate_cost", "fetch_prices", "post_chat_completion", "run_case"]
