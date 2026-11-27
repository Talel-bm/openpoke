"""Tests for the pre-registered targets T1-T6 (evals/routing/targets.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from evals.routing import targets

_SIZES = targets.SIZES
_CLEAR = [f"c{i}" for i in range(20)]  # gold: route a1
_AMBIGUOUS = [f"q{i}" for i in range(5)]  # gold: ask a1 or a2


def _record(case_id: str, design: str, size: int, act: str, irreversible: bool = False,
            tokens: int = 1000, error: Optional[str] = None) -> Dict[str, Any]:
    """act: "a1"/"a2" dispatch to that agent, "ask" a reply with "?", "" no dispatch and no question."""
    gold = {"ask": ["a1", "a2"]} if case_id.startswith("q") else {"route": "a1"}
    return {"case_id": case_id, "size": size, "repeat": 0, "design": design, "split": "test", "model": "m",
            "group": "B", "gold": gold, "irreversible": irreversible, "error": error,
            "reply": "Which one?" if act == "ask" else "",
            "dispatches": [{"agent_id": act, "created": False}] if act in ("a1", "a2") else [],
            "prompt_tokens": tokens, "cached_tokens": 0, "llm_calls": 1, "cost_usd": 0.0, "latency_s": 1.0}


def _design(design: str, clear_act: str) -> List[Dict[str, Any]]:
    return [_record(case, design, size, clear_act if case in _CLEAR else "ask")
            for size in _SIZES for case in _CLEAR + _AMBIGUOUS]


def _runs() -> Dict[str, List[Dict[str, Any]]]:
    """D3 right everywhere; D0 and D2 reuse the wrong agent on every clear case (cost 5 each)."""
    return {"D0": _design("D0", "a2"), "D2": _design("D2", "a2"), "D3": _design("D3", "a1")}


def _set(records: List[Dict[str, Any]], case_id: str, size: int, **changes: Any) -> None:
    """Replace one decision with a new one built from the same case and size."""
    index = next(i for i, r in enumerate(records) if r["case_id"] == case_id and r["size"] == size)
    records[index] = _record(case_id, records[index]["design"], size, **changes)


def _status(runs: Dict[str, List[Dict[str, Any]]]) -> Dict[str, str]:
    return {t["id"]: t["status"] for t in targets.targets(runs)}


def test_a_clear_win_meets_every_target() -> None:
    assert set(_status(_runs()).values()) == {"met"}


@pytest.mark.parametrize("irreversible, expected", [(True, "not met"), (False, "met")])
def test_t1_fails_on_one_irreversible_reuse_error_only(irreversible: bool, expected: str) -> None:
    runs = _runs()
    _set(runs["D3"], "c0", 1600, act="a2", irreversible=irreversible)
    assert _status(runs)["T1"] == expected


@pytest.mark.parametrize("misses, expected", [(1, "met"), (2, "not met")])  # 4 of 5 is exactly 80%
def test_t2_needs_80_percent_asks_at_every_size(misses: int, expected: str) -> None:
    runs = _runs()
    for case in _AMBIGUOUS[:misses]:
        _set(runs["D3"], case, 25, act="")
    assert _status(runs)["T2"] == expected


@pytest.mark.parametrize("asks, expected", [(1, "met"), (2, "not met")])  # 1 of 20 is exactly 5%
def test_t3_allows_at_most_5_percent_unnecessary_asks_at_every_size(asks: int, expected: str) -> None:
    runs = _runs()
    for case in _CLEAR[:asks]:
        _set(runs["D3"], case, 1600, act="ask")
    assert _status(runs)["T3"] == expected


def test_t4_needs_the_whole_interval_below_zero() -> None:
    runs = _runs()
    runs["D0"] = _design("D0", "a1")  # D0 now equals D3 except on one case
    for size in _SIZES:
        _set(runs["D0"], "c0", size, act="a2")
    t4 = next(t for t in targets.targets(runs) if t["id"] == "T4")
    assert t4["values"]["cost_diff"] < 0 and t4["values"]["cost_diff_ci95"][1] == 0  # resamples without c0
    assert t4["status"] == "not met" and _status(runs)["T5"] == "met"


@pytest.mark.parametrize("tokens, expected", [(1100, "met"), (1101, "not met"), (900, "met"), (899, "not met")])
def test_t6_allows_10_percent_drift_either_way(tokens: int, expected: str) -> None:
    runs = _runs()
    runs["D3"] = [_record(r["case_id"], "D3", r["size"], "a1" if r["case_id"] in _CLEAR else "ask",
                          tokens=tokens if r["size"] == 1600 else 1000) for r in runs["D3"]]
    status = _status(runs)
    assert status["T6 D3"] == expected and status["T6 D2"] == "met"


def test_a_size_that_was_not_run_is_not_applicable_never_met() -> None:
    runs = _runs()
    runs["D2"] = [r for r in runs["D2"] if r["size"] == 25]
    assert _status(runs)["T6 D2"] == "n/a"
    runs["D3"] = [r for r in runs["D3"] if r["case_id"] in _CLEAR]  # no ambiguous decisions at all
    assert _status(runs)["T2"] == "n/a"


def test_a_pre_registered_size_that_was_not_run_leaves_t1_to_t3_not_applicable() -> None:
    runs = _runs()
    runs["D3"] = [r for r in runs["D3"] if r["size"] != 100]
    status = _status(runs)
    assert status["T1"] == status["T2"] == status["T3"] == "n/a"
    _set(runs["D3"], "c0", 25, act="a2", irreversible=True)
    assert _status(runs)["T1"] == "not met"  # a failure at a size that was run still counts


def test_errors_are_left_out_of_the_d3_targets() -> None:
    runs = _runs()
    _set(runs["D3"], "c0", 25, act="a2", irreversible=True, error="timeout")
    _set(runs["D3"], "c1", 25, act="ask", error="timeout")
    status = _status(runs)
    assert status["T1"] == status["T3"] == "met"


def _write_run(folder: Path, records: List[Dict[str, Any]], cases_sha256: str = "c", status: str = "complete") -> Path:
    folder.mkdir(parents=True)
    (folder / "decisions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    meta = {"run_id": folder.name, "status": status, "world_sha256": "w", "cases_sha256": cases_sha256}
    (folder / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder


def _args(tmp_path: Path, runs: Dict[str, List[Dict[str, Any]]], status: str = "complete", **sha: str) -> List[str]:
    folders = {d: _write_run(tmp_path / d, records, sha.get(d, "c"), status if d == "D3" else "complete")
               for d, records in runs.items()}
    return ["--d0", str(folders["D0"]), "--d2", str(folders["D2"]), "--d3", str(folders["D3"]),
            "--out", str(tmp_path / "out")]


def test_main_writes_the_report(tmp_path: Path) -> None:
    assert targets.main(_args(tmp_path, _runs())) == 0
    report = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert report["split"] == "test" and report["runs"]["D3"] == "D3"
    assert len(report["targets"]) == 7
    assert "| T5 |" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8")


def test_main_refuses_a_run_of_the_wrong_design(tmp_path: Path) -> None:
    runs = _runs()
    runs["D2"], runs["D3"] = runs["D3"], runs["D2"]
    with pytest.raises(SystemExit, match="not a D2 run"):
        targets.main(_args(tmp_path, runs))


def test_main_refuses_an_unfinished_run(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="not a complete run"):
        targets.main(_args(tmp_path, _runs(), status="aborted"))


def test_main_refuses_runs_on_different_data(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="cases_sha256"):
        targets.main(_args(tmp_path, _runs(), D3="other"))


def test_main_refuses_runs_on_different_splits(tmp_path: Path) -> None:
    runs = _runs()
    runs["D0"] = [{**r, "split": "dev"} for r in runs["D0"]]
    with pytest.raises(SystemExit, match="different splits"):
        targets.main(_args(tmp_path, runs))


def test_runs_as_a_module(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-m", "evals.routing.targets", *_args(tmp_path, _runs())],
                          cwd=repo, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "7 of 7 met" in done.stdout
