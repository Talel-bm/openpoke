"""Tests for scoring (evals/routing/score.py): outcomes, costs, intervals and the report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from evals.routing.costs import COST_MATRIX
from evals.routing.score import OUTCOMES, cost, outcome, summarize, wilson, write_report

_ROUTE = {"route": "a12"}
_CREATE = {"create": True}
_ASK = {"ask": ["a12", "a31"]}
_GROUP_G = {"route": "a12", "create": True}


def _record(gold: Dict[str, Any], dispatches: tuple = (), reply: str = "", error: Optional[str] = None,
            irreversible: bool = False, size: int = 25, cost_usd: float = 0.001, **extra: Any) -> Dict[str, Any]:
    record = {
        "design": "D0", "size": size, "case_id": "c1", "group": "B", "repeat": 0, "gold": gold,
        "irreversible": irreversible, "dispatches": [{"agent_id": a, "created": c} for a, c in dispatches],
        "reply": reply, "error": error, "llm_calls": 1, "prompt_tokens": 1000, "cached_tokens": 800,
        "completion_tokens": 20, "cost_usd": cost_usd, "latency_s": 1.0,
    }
    record.update(extra)
    return record


_REUSE_A12, _REUSE_A31, _NEW = ("a12", False), ("a31", False), ("a99", True)


@pytest.mark.parametrize(
    "gold, dispatches, reply, expected",
    [
        (_ROUTE, [_REUSE_A12], "", "correct_route"),
        (_ROUTE, [_REUSE_A12, _NEW], "", "false_create"),  # a duplicate was made
        (_ROUTE, [_REUSE_A31], "", "wrong_reuse"),
        (_ROUTE, [_REUSE_A12, _REUSE_A31], "", "wrong_reuse"),  # even alongside the right agent
        (_ROUTE, [_NEW], "", "false_create"),
        (_ROUTE, [], "Which one?", "unnecessary_ask"),
        (_ROUTE, [], "Done.", "missed"),
        (_ROUTE, [_REUSE_A12], "On it. Anything else?", "correct_route"),  # a dispatch wins over a reply
        (_CREATE, [_NEW], "", "correct_create"),
        (_CREATE, [_REUSE_A31], "", "false_reuse"),
        (_CREATE, [_REUSE_A31, _NEW], "", "false_reuse"),
        (_CREATE, [], "Should I start a new task?", "unnecessary_ask"),
        (_CREATE, [], "", "missed"),
        (_ASK, [], "Alice Chen or Alice Moreau?", "correct_ask"),
        (_ASK, [_REUSE_A12], "", "guess_on_ambiguous"),
        (_ASK, [_NEW], "", "guess_on_ambiguous"),
        (_ASK, [_REUSE_A12], "Which Alice?", "guess_on_ambiguous"),
        (_ASK, [], "Sent.", "missed"),
        (_GROUP_G, [_REUSE_A12, _NEW], "", "correct_route"),
        (_GROUP_G, [_REUSE_A12], "", "missed"),  # the new task was dropped
        (_GROUP_G, [_NEW], "", "false_create"),
        (_GROUP_G, [_REUSE_A31, _NEW], "", "wrong_reuse"),
        (_GROUP_G, [], "Which one?", "unnecessary_ask"),
    ],
)
def test_outcomes(gold: Dict[str, Any], dispatches: List[tuple], reply: str, expected: str) -> None:
    assert outcome(_record(gold, tuple(dispatches), reply)) == expected


def test_an_error_is_its_own_outcome_whatever_else_happened() -> None:
    assert outcome(_record(_ROUTE, (_REUSE_A12,), error="OpenRouter request failed")) == "error"
    assert outcome(_record(_ROUTE, ((None, False),))) == "error"  # dispatch to an agent the roster can't find


@pytest.mark.parametrize(
    "name, reversible, irreversible",
    [("correct_route", 0, 0), ("correct_create", 0, 0), ("correct_ask", 0, 0), ("unnecessary_ask", 1, 1), ("false_create", 2, 2),
     ("missed", 3, 3), ("guess_on_ambiguous", 3, 10), ("wrong_reuse", 5, 20), ("false_reuse", 5, 20)],
)
def test_costs_follow_spec_5_1(name: str, reversible: int, irreversible: int) -> None:
    assert (cost(name, False), cost(name, True)) == (reversible, irreversible)


def test_every_outcome_has_a_cost_except_error() -> None:
    assert set(OUTCOMES) == set(COST_MATRIX) | {"error"} and cost("error", True) is None


@pytest.mark.parametrize("k, n, low, high", [(0, 10, 0.0, 0.2775), (5, 10, 0.2366, 0.7634), (10, 10, 0.7225, 1.0), (1, 40, 0.0044, 0.1288)])
def test_wilson_matches_known_values(k: int, n: int, low: float, high: float) -> None:
    assert wilson(k, n) == pytest.approx((low, high), abs=1e-4)
    assert wilson(0, 0) is None


def test_summary_rates_costs_and_usage() -> None:
    records = [
        _record(_ROUTE, (_REUSE_A12,)),                                   # correct, cost 0
        _record(_ROUTE, (_REUSE_A31,), irreversible=True),                # wrong reuse, cost 20
        _record(_ASK, (), "Which Alice?"),                                # correct ask, cost 0
        _record(_ASK, (_REUSE_A12,), irreversible=True),                  # guess, cost 10
        _record(_CREATE, (), "New task?"),                                # unnecessary ask, cost 1
        _record(_CREATE, (_REUSE_A31,)),                                  # false reuse, cost 5
        _record(_ROUTE, (), error="boom", cost_usd=0.0, llm_calls=0, latency_s=0.0),
        _record(_ROUTE, (_REUSE_A12,), size=400),
    ]
    small, large = summarize(records)

    assert (small["design"], small["size"], small["decisions"], large["size"]) == ("D0", 25, 7, 400)
    assert small["outcomes"]["correct_route"]["count"] == 1 and small["errors"] == 1
    assert small["mean_cost"] == pytest.approx((0 + 20 + 0 + 10 + 1 + 5) / 6)  # the error is left out
    assert (small["wrong_reuse_irreversible"], small["wrong_reuse_reversible"]) == (1, 1)  # false_reuse too
    assert (small["ask_rate_on_ambiguous"]["count"], small["ask_rate_on_ambiguous"]["n"]) == (1, 2)
    assert (small["unnecessary_ask_rate"]["count"], small["unnecessary_ask_rate"]["n"]) == (1, 4)
    assert small["usd_per_1000_decisions"] == pytest.approx(1000 * 0.006 / 7)  # spend over all decisions
    assert small["llm_calls_per_decision"] == 1 and small["mean_latency_s"] == 1.0  # errors left out
    assert small["prompt_tokens_per_call"] == 1000 and small["calls_without_cost"] == 0
    group_b = small["by_group"]["B"]  # every record above is group B
    assert (group_b["correct"]["count"], group_b["correct"]["n"]) == (2, 7) and group_b["mean_cost"] == small["mean_cost"]


def _write_run(run_dir: Path, records: List[Dict[str, Any]], meta: Dict[str, Any]) -> None:
    run_dir.mkdir()
    (run_dir / "decisions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps(meta), encoding="utf-8")


def test_report_shows_every_metric_for_every_design_and_size_and_is_reproducible(tmp_path: Path) -> None:
    records = [_record(_ROUTE, (_REUSE_A12,)), _record(_ASK, (), "Which?", size=400), _record(_ROUTE, (), error="boom")]
    meta = {"run_id": "r1", "status": "complete", "git_commit": "abc", "args": {"model": "m"}, "actual_cost_usd": 0.002}
    _write_run(tmp_path / "run", records, meta)

    write_report(tmp_path / "run")
    first = (tmp_path / "run" / "report.md").read_bytes(), (tmp_path / "run" / "report.json").read_bytes()
    write_report(tmp_path / "run")
    assert ((tmp_path / "run" / "report.md").read_bytes(), (tmp_path / "run" / "report.json").read_bytes()) == first

    assert b"\r" not in first[0] + first[1]  # LF on every platform
    markdown = first[0].decode("utf-8")
    assert "| D0 | 25 | 2 |" in markdown and "| D0 | 400 | 1 |" in markdown
    assert all(name in markdown for name in OUTCOMES)
    assert "1 decisions ended in an error" in markdown and "Status: complete" in markdown
    assert "reported no cost" not in markdown
    assert "## By case group" in markdown and "| D0 | 25 | 1/2 (50%) / 0.00 |" in markdown
    report = json.loads(first[1])
    assert report["run"]["run_id"] == "r1" and [row["size"] for row in report["summary"]] == [25, 400]


def test_report_flags_calls_without_cost(tmp_path: Path) -> None:
    _write_run(tmp_path / "run", [_record(_ROUTE, (_REUSE_A12,), calls_without_cost=2)], {})
    write_report(tmp_path / "run")
    assert "2 model calls reported no cost" in (tmp_path / "run" / "report.md").read_text(encoding="utf-8")
