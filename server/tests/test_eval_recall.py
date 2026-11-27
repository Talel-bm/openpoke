"""Tests for the offline recall of D2's view and search and D3's hints (evals/routing/recall.py)."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List

import pytest

from evals.routing import recall
from evals.routing import run as run_module
from evals.routing.cases import Case
from server.config import get_settings
from server.services.conversation import get_conversation_log
from server.services.execution import get_agent_roster, get_execution_agent_logs
from test_eval_world import _WORLD


def _case(case_id: str, message: str, gold: Dict[str, Any], **fields: Any) -> Case:
    values = dict(id=case_id, group="A", split="dev", message=message, history_variant="none", irreversible=False,
                  gold=gold, must_mention=[], must_not_mention=[])
    values.update(fields)
    return Case(**values)


@pytest.fixture(autouse=True)
def _small_view(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Three targets with a view of two: the most recent (a3) plus the best match."""
    settings = get_settings()
    monkeypatch.setattr(settings, "user_identities_raw", ",".join(_WORLD["user"]["identities"]))
    monkeypatch.setattr(settings, "hot_set_size", 1)
    monkeypatch.setattr(settings, "view_k", 1)
    monkeypatch.setattr(settings, "search_limit", 1)
    monkeypatch.setattr(settings, "route_min_score", 0.5)
    monkeypatch.setattr(settings, "ambiguity_margin", 0.15)
    yield
    get_agent_roster().clear()
    get_execution_agent_logs().clear_all()
    get_conversation_log().clear()


def _measure(*cases: Case) -> List[Dict[str, Any]]:
    return recall.measure(copy.deepcopy(_WORLD), list(cases), [3])


def test_a_match_is_in_the_view_and_the_search_results() -> None:
    (row,) = _measure(_case("c1", "Move the dentist cleaning", {"route": "a2"}))
    assert row == {"size": 3, "case_id": "c1", "group": "A", "view": True, "search": True, "hints": False}


def test_the_hot_set_counts_for_the_view_only() -> None:
    (row,) = _measure(_case("c1", "Any news?", {"route": "a3"}))  # a3 is the most recently active
    assert (row["view"], row["search"]) == (True, False)


def test_an_unreachable_agent_is_a_miss() -> None:
    (row,) = _measure(_case("c1", "Any news?", {"route": "a1"}))
    assert (row["view"], row["search"]) == (False, False)


def test_an_ask_needs_every_named_agent() -> None:
    (row,) = _measure(_case("c1", "Move the dentist cleaning", {"ask": ["a2", "a3"]}))
    assert (row["view"], row["search"]) == (True, False)  # the view holds both; one search result can't


def test_hints_name_exactly_the_gold_agents() -> None:
    by_address = _case("c1", "Send it to alice@chensbistro.example", {"route": "a1"})
    two_alices = _case("c2", "Email Alice the documents", {"ask": ["a1", "a3"]})
    one_of_two = _case("c3", "Email Alice the documents", {"route": "a1"})
    assert [row["hints"] for row in _measure(by_address, two_alices, one_of_two)] == [True, True, False]


@pytest.fixture
def recall_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """World and cases in tmp_path; the environment main() changes is restored."""
    (tmp_path / "world.json").write_text(json.dumps(_WORLD), encoding="utf-8")
    cases = [_case("c1", "Move the dentist cleaning", {"route": "a2"}), _case("c2", "Any news?", {"route": "a1"}, group="B"),
             _case("c3", "Start a gym search", {"create": True}, group="E"), _case("t1", "x", {"route": "a1"}, split="test")]
    (tmp_path / "cases.jsonl").write_text("\n".join(json.dumps(vars(c)) for c in cases) + "\n", encoding="utf-8")
    monkeypatch.setattr(run_module, "WORLD_PATH", tmp_path / "world.json")
    monkeypatch.setattr(run_module, "CASES_PATH", tmp_path / "cases.jsonl")
    monkeypatch.setenv("OPENPOKE_DATA_DIR", os.environ["OPENPOKE_DATA_DIR"])
    monkeypatch.setenv("USER_IDENTITIES", "")
    return tmp_path


def test_main_reports_each_check_and_skips_create_only_cases(recall_files: Path) -> None:
    out = recall_files / "out"
    assert recall.main(["--sizes", "3", "--out", str(out)]) == 0

    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    view = report["by_size"]["3"]["view"]
    assert (view["count"], view["n"], view["rate"]) == (1, 2, 0.5) and view["ci95"][0] < 0.5 < view["ci95"][1]
    assert report["misses"]["3"] == {"view": ["c2"], "search": ["c2"], "hints": ["c1", "c2"]}  # c3, t1 left out
    assert sorted(report["by_group"]) == ["A", "B"]
    assert "| 3 | 2 | 1 (50%" in (out / "report.md").read_text(encoding="utf-8")


def test_the_same_inputs_give_the_same_report(recall_files: Path) -> None:
    first, second = recall_files / "first", recall_files / "second"
    recall.main(["--sizes", "3", "--out", str(first)])
    recall.main(["--sizes", "3", "--out", str(second)])
    for name in ("report.json", "report.md"):
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_the_test_split_needs_the_frozen_commit(recall_files: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run_module, "_git", lambda *args: "")  # no tags, clean tree
    with pytest.raises(SystemExit, match="frozen-test"):
        recall.main(["--split", "test", "--sizes", "3", "--out", str(recall_files / "out")])
    assert not (recall_files / "out").exists()


def test_the_module_runs_as_a_command() -> None:
    repo = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-m", "evals.routing.recall", "--help"], capture_output=True, text=True, cwd=repo)
    assert done.returncode == 0 and "--split" in done.stdout


def test_importing_recall_does_not_import_server() -> None:
    code = "import sys, evals.routing.recall; print('server' in sys.modules)"
    repo = Path(__file__).resolve().parents[2]
    output = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=repo, check=True).stdout
    assert output.strip() == "False"
