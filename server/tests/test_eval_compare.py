"""Tests for the paired comparison of two eval runs (evals/routing/compare.py)."""

from __future__ import annotations

import gzip
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from evals.routing import compare

_META = {"world_sha256": "w1", "cases_sha256": "c1"}


def _record(case_id: str, reuse: Optional[str], size: int = 25, repeat: int = 0, design: str = "D0",
            error: Optional[str] = None) -> Dict[str, Any]:
    """A decision on a case whose gold is route a1: reuse "a1" is correct (cost 0), "a2" a wrong reuse (cost 5)."""
    return {"case_id": case_id, "size": size, "repeat": repeat, "design": design, "model": "m", "group": "A",
            "gold": {"route": "a1"}, "irreversible": False, "error": error, "reply": "",
            "dispatches": [{"agent_id": reuse, "created": False}] if reuse else []}


def _write_run(folder: Path, records: List[Dict[str, Any]], meta: Dict[str, Any] = _META, packed: bool = False) -> Path:
    folder.mkdir(parents=True)
    text = "".join(json.dumps(record) + "\n" for record in records)
    if packed:  # a committed results/ folder
        (folder / "decisions.jsonl.gz").write_bytes(gzip.compress(text.encode("utf-8")))
        (folder / "report.json").write_text(json.dumps({"run": {"run_id": folder.name, **meta}}), encoding="utf-8")
    else:
        (folder / "decisions.jsonl").write_text(text, encoding="utf-8")
        (folder / "run.json").write_text(json.dumps({"run_id": folder.name, **meta}), encoding="utf-8")
    return folder


def test_mcnemar_matches_the_exact_binomial_test() -> None:
    assert compare.mcnemar_p(5, 0) == pytest.approx(0.0625)
    assert compare.mcnemar_p(0, 5) == pytest.approx(0.0625)
    assert compare.mcnemar_p(3, 3) == 1.0 and compare.mcnemar_p(0, 0) == 1.0
    assert compare.mcnemar_p(10, 2) == pytest.approx(2 * sum(math.comb(12, i) for i in range(3)) / 2 ** 12)


def test_pairs_count_fixed_broken_errors_and_unpaired() -> None:
    a = [_record("c1", "a2"), _record("c2", "a1"), _record("c3", "a1"), _record("c4", "a1", error="boom"), _record("c5", "a1")]
    b = [_record("c1", "a1"), _record("c2", "a2"), _record("c3", "a1"), _record("c4", "a1"), _record("c6", "a1")]
    pairs, unpaired = compare.pair(a, b)
    row = compare.compare(pairs, 200, 0)

    assert unpaired == 2  # c5 in A only, c6 in B only
    assert (row["pairs"], row["errors"], row["fixed"], row["broken"]) == (4, 1, 1, 1)
    assert (row["mean_cost_a"], row["mean_cost_b"], row["cost_diff"]) == (5 / 3, 5 / 3, 0)


def test_the_bootstrap_resamples_whole_cases_and_is_seeded() -> None:
    # c1 improves by 5 in each of its 10 repeats; c2 doesn't change. Resampling decisions would
    # give an interval around 25/11; resampling cases can only give means of 0, ~4.5 or 5.
    pairs = [{"case_id": "c1", "cost_a": 5, "cost_b": 0} for _ in range(10)] + [{"case_id": "c2", "cost_a": 0, "cost_b": 0}]
    low, high = compare.bootstrap_ci(pairs, 2000, 7)
    assert low == pytest.approx(-5) and high == 0
    assert compare.bootstrap_ci(pairs, 2000, 7) == (low, high)
    assert compare.bootstrap_ci([], 10, 0) is None

    varied = [{"case_id": f"c{i}", "cost_a": i, "cost_b": 0} for i in range(8)]
    assert compare.bootstrap_ci(varied, 200, 1) == compare.bootstrap_ci(varied, 200, 1)
    assert len({compare.bootstrap_ci(varied, 200, seed) for seed in range(5)}) > 1  # the seed matters


def test_main_writes_a_deterministic_report_from_runs_and_results(tmp_path: Path) -> None:
    a = _write_run(tmp_path / "A", [_record("c1", "a2"), _record("c2", "a2"), _record("c1", "a2", size=400)], packed=True)
    b = _write_run(tmp_path / "B", [_record(r["case_id"], "a1", size=r["size"], design="D2")
                                    for r in [_record("c1", None), _record("c2", None), _record("c1", None, size=400)]])
    for out in ("first", "second"):
        assert compare.main([str(a), str(b), "--out", str(tmp_path / out), "--resamples", "500"]) == 0

    report = json.loads((tmp_path / "first" / "report.json").read_text(encoding="utf-8"))
    assert (report["a"]["design"], report["b"]["design"]) == ("D0", "D2")
    assert list(report["by_size"]) == ["25", "400", "all"]
    assert report["by_size"]["all"]["fixed"] == 3 and report["by_size"]["all"]["cost_diff"] == -5
    for name in ("report.json", "report.md"):
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    assert "| all | 3 | 0 | 3 | 0 | 0.250 |" in (tmp_path / "first" / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("meta_b", [{"world_sha256": "w2", "cases_sha256": "c1"}, {"world_sha256": "w1", "cases_sha256": "c2"}, {}])
def test_main_refuses_runs_on_different_data(tmp_path: Path, meta_b: Dict[str, Any]) -> None:
    a = _write_run(tmp_path / "A", [_record("c1", "a1")])
    b = _write_run(tmp_path / "B", [_record("c1", "a1")], meta=meta_b)
    with pytest.raises(SystemExit, match="different data"):
        compare.main([str(a), str(b), "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


def test_main_refuses_runs_on_different_models(tmp_path: Path) -> None:
    a = _write_run(tmp_path / "A", [_record("c1", "a1")])
    b = _write_run(tmp_path / "B", [{**_record("c1", "a1"), "model": "other"}])
    with pytest.raises(SystemExit, match="different models: m, other"):
        compare.main([str(a), str(b), "--out", str(tmp_path / "out")])


def test_a_repeated_decision_key_is_refused() -> None:
    with pytest.raises(SystemExit, match="same \\(case, size, repeat\\) twice"):
        compare.pair([_record("c1", "a1"), _record("c1", "a2")], [_record("c1", "a1")])


def test_the_module_runs_as_a_command_without_importing_server() -> None:
    repo = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-m", "evals.routing.compare", "--help"], capture_output=True, text=True, cwd=repo)
    assert done.returncode == 0 and "run_b" in done.stdout
    code = "import sys, evals.routing.compare; print('server' in sys.modules)"
    output = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=repo, check=True).stdout
    assert output.strip() == "False"
