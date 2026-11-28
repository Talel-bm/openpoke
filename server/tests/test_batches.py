"""Tests for per-turn execution batches with a soft deadline (O6): no result waits behind a slow agent."""

from __future__ import annotations

import asyncio
from typing import Callable, Dict, List

import pytest

from server.agents.execution_agent import batch_manager as batch_manager_module
from server.agents.execution_agent.batch_manager import ExecutionBatchManager, mark_turn
from server.agents.execution_agent.runtime import ExecutionResult
from server.config import get_settings


class _GatedRuntime:
    """Finishes at once, or when the test sets the agent's gate."""

    gates: Dict[str, asyncio.Event] = {}

    def __init__(self, agent_name: str) -> None:
        self.agent_name = agent_name

    async def execute(self, instructions: str) -> ExecutionResult:
        if self.agent_name in self.gates:
            await self.gates[self.agent_name].wait()
        return ExecutionResult(agent_name=self.agent_name, success=True, response=f"{self.agent_name} done.")


@pytest.fixture
def manager(monkeypatch: pytest.MonkeyPatch) -> ExecutionBatchManager:
    monkeypatch.setattr(batch_manager_module, "ExecutionAgentRuntime", _GatedRuntime)
    monkeypatch.setattr(_GatedRuntime, "gates", {})
    manager = ExecutionBatchManager()
    manager.sent = []  # type: ignore[attr-defined]

    async def _send(payload: str) -> None:
        manager.sent.append(payload)  # type: ignore[attr-defined]

    monkeypatch.setattr(manager, "_dispatch_to_interaction_agent", _send)
    return manager


def _deadline(monkeypatch: pytest.MonkeyPatch, seconds: float) -> None:
    monkeypatch.setattr(get_settings(), "batch_soft_deadline_seconds", seconds)


def _gate(*names: str) -> None:
    for name in names:
        _GatedRuntime.gates[name] = asyncio.Event()


async def _start_turn(manager: ExecutionBatchManager, *names: str) -> List["asyncio.Task[ExecutionResult]"]:
    """Start agents the way an interaction-agent turn does (runtime.execute), in a task of its own."""

    async def _run() -> List["asyncio.Task[ExecutionResult]"]:
        mark_turn()
        return [asyncio.create_task(manager.execute_agent(name, "Go")) for name in names]

    return await asyncio.create_task(_run())


def _payloads(manager: ExecutionBatchManager) -> List[List[str]]:
    """Each payload's lines, sorted: agents that finish together may finish in either order."""
    return [sorted(payload.split("\n")) for payload in manager.sent]  # type: ignore[attr-defined]


async def _until(condition: Callable[[], bool]) -> None:
    for _ in range(400):
        if condition():
            return
        await asyncio.sleep(0.005)
    raise AssertionError("condition not reached in 2 s")


def test_upstream_batch_holds_every_result_until_the_slowest_agent(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 0)

    async def _main() -> None:
        _gate("Slow")
        slow, fast = await _start_turn(manager, "Slow", "Fast")
        (later,) = await _start_turn(manager, "Later")  # a later turn joins the same batch
        await fast
        await later

        assert manager.sent == []  # head-of-line: both finished, both wait for Slow

        _GatedRuntime.gates["Slow"].set()
        await slow
        assert _payloads(manager) == [["[SUCCESS] Fast: Fast done.", "[SUCCESS] Later: Later done.", "[SUCCESS] Slow: Slow done."]]

    asyncio.run(_main())


def test_soft_deadline_sends_finished_results_while_a_slow_agent_runs(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 0.05)

    async def _main() -> None:
        _gate("Slow")
        slow, fast = await _start_turn(manager, "Slow", "Fast")
        await fast

        await _until(lambda: manager.sent == ["[SUCCESS] Fast: Fast done."])
        assert not slow.done()

        _GatedRuntime.gates["Slow"].set()
        await slow
        assert manager.sent == ["[SUCCESS] Fast: Fast done.", "[SUCCESS] Slow: Slow done."]  # each once
        assert manager._batches == {}

    asyncio.run(_main())


def test_results_after_the_deadline_go_back_one_by_one(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 0.02)

    async def _main() -> None:
        _gate("First", "Second")
        first, second = await _start_turn(manager, "First", "Second")
        await _until(lambda: len(manager._batches) == 1 and all(state.flushed for state in manager._batches.values()))
        assert manager.sent == []  # nothing had finished at the deadline

        _GatedRuntime.gates["First"].set()
        await first
        assert manager.sent == ["[SUCCESS] First: First done."]

        _GatedRuntime.gates["Second"].set()
        await second
        assert manager.sent == ["[SUCCESS] First: First done.", "[SUCCESS] Second: Second done."]

    asyncio.run(_main())


def test_an_agent_started_after_the_deadline_goes_back_alone(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 0.02)

    async def _main() -> None:
        _gate("Slow")
        mark_turn()  # one turn that starts a second agent after its batch's deadline
        slow = asyncio.create_task(manager.execute_agent("Slow", "Go"))
        await _until(lambda: len(manager._batches) == 1 and all(state.flushed for state in manager._batches.values()))
        await manager.execute_agent("Late", "Go")
        assert manager.sent == ["[SUCCESS] Late: Late done."]

        _GatedRuntime.gates["Slow"].set()
        await slow
        assert manager.sent == ["[SUCCESS] Late: Late done.", "[SUCCESS] Slow: Slow done."]

    asyncio.run(_main())


def test_results_within_the_deadline_go_back_together(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 60)

    async def _main() -> None:
        _gate("Dentist", "Gym")
        tasks = await _start_turn(manager, "Dentist", "Gym")
        await _until(lambda: len(manager._pending) == 2)
        (timer,) = [state.timer for state in manager._batches.values()]
        _GatedRuntime.gates["Dentist"].set()
        _GatedRuntime.gates["Gym"].set()
        await asyncio.gather(*tasks)
        await asyncio.sleep(0)

        assert _payloads(manager) == [["[SUCCESS] Dentist: Dentist done.", "[SUCCESS] Gym: Gym done."]]  # one IA turn
        assert manager._batches == {}
        assert timer is not None and timer.cancelled()

    asyncio.run(_main())


def test_each_turn_has_its_own_batch(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 60)

    async def _main() -> None:
        _gate("Slow")
        (slow,) = await _start_turn(manager, "Slow")
        (fast,) = await _start_turn(manager, "Fast")
        await fast

        assert manager.sent == ["[SUCCESS] Fast: Fast done."]  # not held behind the earlier turn

        _GatedRuntime.gates["Slow"].set()
        await slow
        assert manager.sent == ["[SUCCESS] Fast: Fast done.", "[SUCCESS] Slow: Slow done."]

    asyncio.run(_main())


def test_shutdown_cancels_the_deadline(manager, monkeypatch) -> None:
    _deadline(monkeypatch, 0.05)

    async def _main() -> None:
        _gate("Slow", "Fast")
        tasks = await _start_turn(manager, "Slow", "Fast")
        await _until(lambda: len(manager._pending) == 2)
        (timer,) = [state.timer for state in manager._batches.values()]
        await manager.shutdown()
        await asyncio.sleep(0.1)  # past the deadline
        assert timer is not None and timer.cancelled()

        _GatedRuntime.gates["Fast"].set()
        _GatedRuntime.gates["Slow"].set()
        await asyncio.gather(*tasks)
        assert manager.sent == []  # no dispatch after shutdown, as upstream

    asyncio.run(_main())


def test_each_interaction_agent_turn_is_its_own_batch_even_in_one_task(monkeypatch) -> None:
    from server.agents.interaction_agent.runtime import InteractionAgentRuntime, _LoopSummary
    from server.services.conversation import get_conversation_log

    monkeypatch.setattr(get_settings(), "openrouter_api_key", "test-key")
    seen: List[tuple] = []

    async def _loop(self: InteractionAgentRuntime, system_prompt: str, messages: list) -> _LoopSummary:
        async def _agent() -> object:  # an agent's task, as tools._dispatch starts it
            return batch_manager_module._turn.get()

        seen.append((batch_manager_module._turn.get(), await asyncio.create_task(_agent())))
        return _LoopSummary()

    monkeypatch.setattr(InteractionAgentRuntime, "_run_interaction_loop", _loop)

    async def _main() -> None:  # one long-lived task, as the Gmail importance watcher runs its turns
        runtime = InteractionAgentRuntime()
        await runtime.execute("Book a cleaning")
        await runtime.handle_agent_message("Cleaning booked.")
        await runtime.handle_agent_message("Important email watcher notification: renewal due")

    try:
        asyncio.run(_main())
    finally:
        get_conversation_log().clear()

    turns = [turn for turn, _ in seen]
    assert None not in turns and len({id(turn) for turn in turns}) == 3
    assert all(turn is agent_turn for turn, agent_turn in seen)  # an agent carries its turn's key
