"""Tests for evals/routing/tokens.py: the offline execution-agent token report."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from evals.routing import tokens
from server import config
from server.services.execution import get_execution_agent_logs


def _words(text: str) -> int:
    """Stands in for tiktoken, which needs the network the first time."""
    return len(text.split())


def _remove_logs() -> None:
    """measure() appends to the agent's log, so each run starts without one."""
    for name in (tokens._AGENT, tokens._UPSTREAM_TWIN):
        get_execution_agent_logs()._log_path(name).unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def _fresh_logs() -> Iterator[None]:
    _remove_logs()
    yield
    _remove_logs()


def test_limit_cuts_tokens_only_past_the_limit_and_full_logs_are_larger(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = config.get_settings().model_copy(update={"agent_history_limit": 10})  # whatever the env says
    monkeypatch.setattr(config, "get_settings", lambda: settings)

    small, large = tokens.measure([3, 12], seed=0, count=_words)

    assert small["tokens_limited"] == small["tokens_whole_history"]
    assert large["tokens_limited"] < large["tokens_whole_history"]
    assert large["log_bytes_full"] > large["log_bytes_upstream"]


def test_same_seed_gives_the_same_report(tmp_path: Path) -> None:
    tokens.write_report(tmp_path / "first", 0, tokens.measure([5], seed=0, count=_words))
    _remove_logs()
    tokens.write_report(tmp_path / "second", 0, tokens.measure([5], seed=0, count=_words))

    for report in ("report.json", "report.md"):
        assert (tmp_path / "first" / report).read_bytes() == (tmp_path / "second" / report).read_bytes()
