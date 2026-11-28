"""Pre-registered targets T1-T6 (evals/routing/PREREGISTRATION.md section 3), met or not met.

    uv run python -m evals.routing.targets --d0 evals/routing/results/<D0 run> \
        --d2 evals/routing/results/<D2 run> --d3 evals/routing/results/<D3 run>

No model calls. Reads the three runs' decisions and applies the rules as written before
the test run: T1-T3 on D3 at every size, T4 (D0 vs D3) and T5 (D2 vs D3) on the pooled
paired comparison, T6 on D2 and D3 prompt tokens per call from 25 to 1,600 agents. A
target with no data (for example a pre-registered size that was not run) is "n/a", never
"met". Only complete runs are accepted.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .compare import RESULTS_DIR, compare, load_run, pair
from .score import _number, _table, _write, summarize  # shared on purpose: same outcomes and rates

MIN_ASK_RATE = 0.80  # T2
MAX_UNNECESSARY_ASK_RATE = 0.05  # T3
MAX_TOKEN_DRIFT = 0.10  # T6, either direction
SIZES = (25, 100, 400, 1600)  # the pre-registered rosters; "every size" means these
_RESAMPLES, _SEED = 10_000, 0  # same as compare.py's defaults
_SAME_DATA = ("world_sha256", "cases_sha256")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.targets", description=__doc__.splitlines()[0])
    for design in ("d0", "d2", "d3"):
        parser.add_argument(f"--{design}", type=Path, required=True, help=f"{design.upper()} run folder")
    parser.add_argument("--out", type=Path, help="report folder (default: results/targets-<split>)")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    runs = {"D0": load_run(args.d0), "D2": load_run(args.d2), "D3": load_run(args.d3)}
    for design, (meta, records) in runs.items():
        if not records or {r["design"] for r in records} != {design}:
            raise SystemExit(f"--{design.lower()} is not a {design} run")
        if meta.get("status") != "complete":
            raise SystemExit(f"--{design.lower()} is not a complete run (status {meta.get('status')!r})")
    for key in _SAME_DATA:
        if len({meta.get(key) for meta, _r in runs.values()}) != 1 or not runs["D0"][0].get(key):
            raise SystemExit(f"the runs used different or unrecorded data ({key})")
    all_records = [r for _meta, records in runs.values() for r in records]
    for field in ("model", "split"):
        if len({r[field] for r in all_records}) > 1:
            raise SystemExit(f"the runs used different {field}s")
    summary = {"split": all_records[0]["split"], "model": all_records[0]["model"],
               "runs": {design: meta.get("run_id") for design, (meta, _r) in runs.items()},
               "targets": targets({design: records for design, (_meta, records) in runs.items()})}
    out = args.out or RESULTS_DIR / f"targets-{summary['split']}"
    out.mkdir(parents=True, exist_ok=True)
    _write(out / "report.json", json.dumps(summary, indent=2) + "\n")
    _write(out / "report.md", _markdown(summary))
    print(f"{sum(t['status'] == 'met' for t in summary['targets'])} of {len(summary['targets'])} met; "
          f"report: {out / 'report.md'}")
    return 0


def targets(records: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """T1-T6, each with its value per size (and pooled where the rule uses it) and a status."""
    d3 = {row["size"]: row for row in summarize(records["D3"])}
    t1 = {size: d3[size]["wrong_reuse_irreversible"] if size in d3 else None for size in SIZES}
    t2 = {size: d3[size]["ask_rate_on_ambiguous"]["rate"] if size in d3 else None for size in SIZES}
    t3 = {size: d3[size]["unnecessary_ask_rate"]["rate"] if size in d3 else None for size in SIZES}
    return [
        _target("T1", "D3 irreversible reuse errors = 0, every size", t1, lambda v: v == 0),
        _target("T2", "D3 ask rate on ambiguous cases >= 80%, every size", t2, lambda v: v >= MIN_ASK_RATE),
        _target("T3", "D3 unnecessary-ask rate <= 5%, every size", t3, lambda v: v <= MAX_UNNECESSARY_ASK_RATE),
        _cost_target("T4", "D3 mean cost below D0, pooled, interval below 0", records["D0"], records["D3"]),
        _cost_target("T5", "D3 mean cost below D2, pooled, interval below 0", records["D2"], records["D3"]),
        *[_token_target(design, records[design]) for design in ("D2", "D3")],
    ]


def _target(target_id: str, rule: str, values: Dict[int, Optional[float]], ok: Any) -> Dict[str, Any]:
    """Not met when a size that was run fails `ok`; else n/a when a size has no value; else met."""
    if any(v is not None and not ok(v) for v in values.values()):
        status = "not met"
    else:
        status = "n/a" if None in values.values() else "met"
    return {"id": target_id, "rule": rule, "values": {str(size): v for size, v in sorted(values.items())}, "status": status}


def _cost_target(target_id: str, rule: str, records_a: List[Dict[str, Any]], records_b: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Met when the pooled cost_diff (B - A) and its whole 95% interval are below 0."""
    pooled = compare(pair(records_a, records_b)[0], _RESAMPLES, _SEED)
    diff, ci = pooled["cost_diff"], pooled["cost_diff_ci95"]
    status = "n/a" if diff is None or ci is None else "met" if diff < 0 and ci[1] < 0 else "not met"
    return {"id": target_id, "rule": rule, "values": {"cost_diff": diff, "cost_diff_ci95": ci, "pairs": pooled["pairs"]},
            "status": status}


def _token_target(design: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """T6 for one design: prompt tokens per call at 1,600 agents within 10% of those at 25."""
    per_call = {row["size"]: row["prompt_tokens_per_call"] for row in summarize(records)}
    low, high = per_call.get(25), per_call.get(1600)
    drift = (high - low) / low if low and high is not None else None
    status = "n/a" if drift is None else "met" if abs(drift) <= MAX_TOKEN_DRIFT else "not met"
    return {"id": f"T6 {design}", "rule": f"{design} prompt tokens per call within 10% from 25 to 1,600 agents",
            "values": {"25": low, "1600": high, "drift": drift}, "status": status}


def _markdown(summary: Dict[str, Any]) -> str:
    runs = ", ".join(f"{design} {run_id}" for design, run_id in summary["runs"].items())
    rows = [[t["id"], t["rule"], _values_cell(t["values"]), t["status"]] for t in summary["targets"]]
    return "\n".join([
        f"# Pre-registered targets ({summary['split']} split)", "",
        f"Model {summary['model']}. Runs: {runs}.", "",
        *_table(["target", "rule", "values", "status"], rows), "",
    ])


def _values_cell(values: Dict[str, Any]) -> str:
    def cell(value: Any) -> str:
        if isinstance(value, (list, tuple)):
            return "[" + ", ".join(_number(v, 2) for v in value) + "]"
        return _number(value, 3) if isinstance(value, float) else str(value)
    return "; ".join(f"{key}: {cell(value)}" for key, value in values.items())


if __name__ == "__main__":
    raise SystemExit(main())
