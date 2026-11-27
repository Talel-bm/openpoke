"""Threshold curve for D3 on dev: one run per grid point, and the point the selection rule picks.

    uv run python -m evals.routing.tune evals/routing/results/<run 1> evals/routing/results/<run 2> ...

Raw evals/routing/runs/<run> folders work too. No model calls. Each run is a D3 dev run with its own ROUTE_MIN_SCORE and
AMBIGUITY_MARGIN (recorded in run.json). The rule was fixed before any D3 run:
the lowest mean cost pooled over sizes, among points with no irreversible wrong
reuse; but if the 95% interval of its paired cost difference to the placeholder
point includes 0, the placeholder is kept. A placeholder point that made an
irreversible wrong reuse is not eligible, so then the best point is chosen.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .compare import RESULTS_DIR, bootstrap_ci, compare, load_run, pair
from .score import _number, _table, _write, cost, outcome  # shared on purpose: same outcomes and costs

PLACEHOLDER = (0.5, 0.15)  # ROUTE_MIN_SCORE, AMBIGUITY_MARGIN before tuning
_RESAMPLES, _SEED = 10_000, 0


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.tune", description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+", help="D3 dev run folders, one per grid point")
    parser.add_argument("--out", type=Path, default=RESULTS_DIR / "tune-dev", help="report folder")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    runs = [(run_dir, *load_run(run_dir)) for run_dir in args.runs]
    for run_dir, meta, records in runs:
        if {r["design"] for r in records} != {"D3"} or {r["split"] for r in records} != {"dev"}:
            raise SystemExit(f"{run_dir} is not a D3 dev run")
    if len({(meta.get("world_sha256"), meta.get("cases_sha256")) for _d, meta, _r in runs}) > 1:
        raise SystemExit("the runs used different world or case files")
    points = [point(run_dir, meta, records) for run_dir, meta, records in runs]
    if any(None in p["thresholds"] for p in points):
        raise SystemExit("a run has no thresholds in run.json (runs from before D3 record none)")
    if len({p["thresholds"] for p in points}) != len(points):
        raise SystemExit("two runs have the same thresholds")
    summary = {"cases": len({r["case_id"] for _d, _m, records in runs for r in records}),
               "points": points, "choice": choose(points, runs)}
    args.out.mkdir(parents=True, exist_ok=True)
    _write(args.out / "report.json", json.dumps(summary, indent=2) + "\n")
    _write(args.out / "report.md", _markdown(summary))
    print(f"{len(points)} points; chosen {summary['choice']['thresholds']}; report: {args.out / 'report.md'}")
    return 0


def point(run_dir: Path, meta: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One grid point: its thresholds, pooled and per-size metrics, and what the gate did."""
    thresholds = meta.get("thresholds") or {}
    outcomes = [outcome(r) for r in records]
    scored = [(name, r) for name, r in zip(outcomes, records) if name != "error"]
    costs = [{"case_id": r["case_id"], "cost_a": 0, "cost_b": cost(name, r["irreversible"])} for name, r in scored]
    no_dispatch = [r for name, r in scored if not r["dispatches"] and r["reply"]]
    return {
        "run": run_dir.name,
        "thresholds": (thresholds.get("route_min_score"), thresholds.get("ambiguity_margin")),
        "decisions": len(records),
        "errors": len(records) - len(scored),
        "mean_cost": _mean([c["cost_b"] for c in costs]),
        "mean_cost_ci95": bootstrap_ci(costs, _RESAMPLES, _SEED),  # cost_b - 0, resampling whole cases
        "by_size": {size: _mean([cost(name, r["irreversible"]) for name, r in scored if r["size"] == size])
                    for size in sorted({r["size"] for r in records})},
        "wrong_reuse_irreversible": sum(r["irreversible"] for name, r in scored if name in ("wrong_reuse", "false_reuse")),
        "outcomes": dict(sorted(Counter(outcomes).items())),
        "gate": dict(sorted(Counter(g["code"] for r in records for g in r.get("gate", [])).items())),
        # A reply that asks without "?" is scored as missed (score.py); counted to see how often it happens.
        "replies_without_question_mark": sum("?" not in r["reply"] for r in no_dispatch),
    }


def choose(points: List[Dict[str, Any]], runs: List[Tuple[Path, Dict[str, Any], List[Dict[str, Any]]]]) -> Dict[str, Any]:
    """Apply the pre-set rule (module docstring) and say why."""
    eligible = [p for p in points if p["wrong_reuse_irreversible"] == 0 and p["mean_cost"] is not None]
    if not eligible:
        return {"thresholds": PLACEHOLDER, "why": "every point made an irreversible wrong reuse; placeholder kept"}
    best = min(eligible, key=lambda p: (p["mean_cost"], _distance(p), p["run"]))
    placeholder = next((p for p in eligible if p["thresholds"] == PLACEHOLDER), None)
    if placeholder is None or best is placeholder:
        return {"thresholds": best["thresholds"], "why": "lowest pooled mean cost"}
    by_run = {run_dir.name: records for run_dir, _meta, records in runs}
    pairs, _unpaired = pair(by_run[placeholder["run"]], by_run[best["run"]])
    diff = compare(pairs, _RESAMPLES, _SEED)
    ci = diff["cost_diff_ci95"]
    if ci is None or ci[0] <= 0 <= ci[1]:
        return {"thresholds": PLACEHOLDER, "why": "the best point's paired difference to the placeholder includes 0",
                "best": best["thresholds"], "cost_diff": diff["cost_diff"], "cost_diff_ci95": ci}
    return {"thresholds": best["thresholds"], "why": "lower than the placeholder; the paired interval excludes 0",
            "cost_diff": diff["cost_diff"], "cost_diff_ci95": ci}


def _distance(p: Dict[str, Any]) -> float:
    return abs(p["thresholds"][0] - PLACEHOLDER[0]) + abs(p["thresholds"][1] - PLACEHOLDER[1])


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _markdown(summary: Dict[str, Any]) -> str:
    points = sorted(summary["points"], key=lambda p: p["thresholds"])
    sizes = sorted({size for p in points for size in p["by_size"]})
    choice = summary["choice"]
    lines = [
        "# D3 threshold curve (dev split)",
        "",
        "One D3 dev run per point. Mean cost is per decision (costs.py), errors left out, pooled over sizes, with "
        f"a 95% bootstrap interval that resamples whole cases ({summary['cases']} cases, so the intervals are wide; "
        "the rule uses the paired interval against the placeholder, not these). "
        "Rule, fixed before the runs: lowest pooled mean cost among points with no irreversible wrong reuse; if "
        "the paired interval of its difference to the placeholder (0.5, 0.15) includes 0, keep the placeholder.",
        "",
        f"Chosen: ROUTE_MIN_SCORE {choice['thresholds'][0]}, AMBIGUITY_MARGIN {choice['thresholds'][1]} "
        f"({choice['why']}).",
        "",
        *_table(["min score", "margin", "decisions", "errors", "mean cost [95%]", *(f"{s} agents" for s in sizes),
                 "irrev. wrong reuse", "gate refusals", "replies without ?", "run"],
                [[*p["thresholds"], p["decisions"], p["errors"], _cost_cell(p),
                  *(_number(p["by_size"].get(s), 2) for s in sizes), p["wrong_reuse_irreversible"],
                  ", ".join(f"{code} {n}" for code, n in p["gate"].items()) or "-",
                  p["replies_without_question_mark"], p["run"]] for p in points]),
    ]
    return "\n".join(lines) + "\n"


def _cost_cell(p: Dict[str, Any]) -> str:
    ci = p["mean_cost_ci95"]
    return f"{_number(p['mean_cost'], 2)} [{_number(ci[0], 2)}, {_number(ci[1], 2)}]" if ci else _number(p["mean_cost"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
