"""Tests for the D3 threshold curve and its selection rule (evals/routing/tune.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from evals.routing import tune

_CASES = ("c1", "c2", "c3", "c4")


def _record(case_id: str, reuse: Optional[str], size: int = 25, irreversible: bool = False,
            gate: List[Dict[str, str]] = (), reply: str = "") -> Dict[str, Any]:
    """A D3 dev decision on a case whose gold is route a1: "a1" is correct (cost 0), "a2" a wrong reuse."""
    return {"case_id": case_id, "size": size, "repeat": 0, "design": "D3", "split": "dev", "model": "m",
            "group": "A", "gold": {"route": "a1"}, "irreversible": irreversible, "error": None, "reply": reply,
            "dispatches": [{"agent_id": reuse, "created": False}] if reuse else [], "gate": list(gate)}


def _run(folder: Path, thresholds: tuple, records: List[Dict[str, Any]], **meta: Any) -> Path:
    folder.mkdir(parents=True)
    (folder / "decisions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    run_meta = {"world_sha256": "w", "cases_sha256": "c",
                "thresholds": {"route_min_score": thresholds[0], "ambiguity_margin": thresholds[1]}, **meta}
    (folder / "run.json").write_text(json.dumps(run_meta), encoding="utf-8")
    return folder


def _choose(tmp_path: Path, placeholder: List[Dict[str, Any]], other: List[Dict[str, Any]]) -> Dict[str, Any]:
    runs = [_run(tmp_path / "p", tune.PLACEHOLDER, placeholder), _run(tmp_path / "o", (0.6, 0.3), other)]
    assert tune.main([*map(str, runs), "--out", str(tmp_path / "out")]) == 0
    return json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))["choice"]


def test_a_point_clearly_better_than_the_placeholder_is_chosen(tmp_path: Path) -> None:
    choice = _choose(tmp_path, [_record(c, "a2") for c in _CASES], [_record(c, "a1") for c in _CASES])
    assert choice["thresholds"] == [0.6, 0.3] and choice["cost_diff"] == -5 and choice["cost_diff_ci95"] == [-5, -5]


def test_the_placeholder_is_kept_when_the_paired_interval_includes_zero(tmp_path: Path) -> None:
    placeholder = [_record("c1", "a2"), *(_record(c, "a1") for c in _CASES[1:])]  # mean 1.25
    # Better on c1 (-5), worse on c2 (an unnecessary ask, +1): mean 0.25, but resamples of c2 alone are worse.
    other = [_record("c1", "a1"), _record("c2", None, reply="Which one?"), _record("c3", "a1"), _record("c4", "a1")]
    choice = _choose(tmp_path, placeholder, other)
    assert choice["thresholds"] == [0.5, 0.15] and choice["best"] == [0.6, 0.3] and "includes 0" in choice["why"]


def test_a_point_with_an_irreversible_wrong_reuse_is_never_chosen(tmp_path: Path) -> None:
    placeholder = [_record(c, "a2") for c in _CASES]  # reversible wrong reuses: mean cost 5
    other = [_record("c1", "a2", irreversible=True), *(_record(c, "a1") for c in _CASES[1:])]  # mean 5, irreversible
    choice = _choose(tmp_path, placeholder, other)
    assert choice["thresholds"] == [0.5, 0.15] and choice["why"] == "lowest pooled mean cost"


def test_a_cheaper_point_with_an_irreversible_wrong_reuse_loses_to_a_safe_one(tmp_path: Path) -> None:
    cases = [f"c{i}" for i in range(1, 9)]
    risky = [_record("c1", "a2", irreversible=True), *(_record(c, "a1") for c in cases[1:])]  # mean 20/8 = 2.5
    safe = [_record(c, "a2" if i < 5 else "a1") for i, c in enumerate(cases)]  # 5 reversible errors: 25/8
    runs = [_run(tmp_path / "r", (0.6, 0.3), risky), _run(tmp_path / "s", (0.9, 0.1), safe)]
    assert tune.main([*map(str, runs), "--out", str(tmp_path / "out")]) == 0
    choice = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))["choice"]
    assert choice["thresholds"] == [0.9, 0.1]


def test_an_ineligible_placeholder_gives_way_to_the_best_safe_point(tmp_path: Path) -> None:
    placeholder = [_record("c1", "a2", irreversible=True), *(_record(c, "a1") for c in _CASES[1:])]
    other = [_record("c1", "a2"), *(_record(c, "a1") for c in _CASES[1:])]  # one reversible wrong reuse
    choice = _choose(tmp_path, placeholder, other)
    assert choice["thresholds"] == [0.6, 0.3] and choice["why"] == "lowest pooled mean cost"


def test_the_report_counts_gate_results_and_asks_without_a_question_mark(tmp_path: Path) -> None:
    records = [_record("c1", None, gate=[{"tool": "send_message_to_agent", "code": "AMBIGUOUS"}], reply="Which one?"),
               _record("c2", None, gate=[{"tool": "send_message_to_agent", "code": "AMBIGUOUS"}],
                       reply="Tell me which Alice you mean."),
               _record("c3", "a1", gate=[{"tool": "create_agent", "code": "EXISTS"}])]
    run = _run(tmp_path / "p", tune.PLACEHOLDER, records)
    for out in ("first", "second"):
        assert tune.main([str(run), "--out", str(tmp_path / out)]) == 0
    (point,) = json.loads((tmp_path / "first" / "report.json").read_text(encoding="utf-8"))["points"]
    assert point["gate"] == {"AMBIGUOUS": 2, "EXISTS": 1} and point["replies_without_question_mark"] == 1
    # an unnecessary ask (1), an ask without "?" scored as missed (3), a correct route (0)
    assert point["by_size"] == {"25": pytest.approx(4 / 3)} and point["mean_cost"] == pytest.approx(4 / 3)
    for name in ("report.json", "report.md"):
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    assert "| 0.5 | 0.15 | 3 | 0 |" in (tmp_path / "first" / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("change, message", [
    ({"design": "D2"}, "not a D3 dev run"), ({"split": "test"}, "not a D3 dev run"),
])
def test_only_d3_dev_runs_are_accepted(tmp_path: Path, change: Dict[str, Any], message: str) -> None:
    run = _run(tmp_path / "p", tune.PLACEHOLDER, [{**_record("c1", "a1"), **change}])
    with pytest.raises(SystemExit, match=message):
        tune.main([str(run), "--out", str(tmp_path / "out")])


def test_runs_on_other_data_or_with_the_same_thresholds_are_refused(tmp_path: Path) -> None:
    a = _run(tmp_path / "a", tune.PLACEHOLDER, [_record("c1", "a1")])
    b = _run(tmp_path / "b", (0.6, 0.3), [_record("c1", "a1")], world_sha256="other")
    c = _run(tmp_path / "c", tune.PLACEHOLDER, [_record("c1", "a1")])
    with pytest.raises(SystemExit, match="different world or case files"):
        tune.main([str(a), str(b), "--out", str(tmp_path / "out")])
    with pytest.raises(SystemExit, match="same thresholds"):
        tune.main([str(a), str(c), "--out", str(tmp_path / "out")])


def test_a_run_without_thresholds_is_refused(tmp_path: Path) -> None:
    run = _run(tmp_path / "p", tune.PLACEHOLDER, [_record("c1", "a1")])
    (run / "run.json").write_text(json.dumps({"world_sha256": "w", "cases_sha256": "c"}), encoding="utf-8")
    with pytest.raises(SystemExit, match="no thresholds"):
        tune.main([str(run), "--out", str(tmp_path / "out")])


def test_an_exact_tie_does_not_depend_on_argument_order(tmp_path: Path) -> None:
    a = _run(tmp_path / "a", (0.6, 0.3), [_record("c1", "a1")])
    b = _run(tmp_path / "b", (0.4, 0.0), [_record("c1", "a1")])  # same cost, same distance to the placeholder
    for order, out in (([a, b], "ab"), ([b, a], "ba")):
        assert tune.main([*map(str, order), "--out", str(tmp_path / out)]) == 0
    for out in ("ab", "ba"):  # the run name breaks the tie: "a"
        report = json.loads((tmp_path / out / "report.json").read_text(encoding="utf-8"))
        assert report["choice"]["thresholds"] == [0.6, 0.3]


def test_the_module_runs_as_a_command_without_importing_server() -> None:
    repo = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-m", "evals.routing.tune", "--help"], capture_output=True, text=True, cwd=repo)
    assert done.returncode == 0 and "runs" in done.stdout
    code = "import sys, evals.routing.tune; print('server' in sys.modules)"
    output = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=repo, check=True).stdout
    assert output.strip() == "False"
