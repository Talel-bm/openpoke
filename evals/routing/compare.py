"""Paired comparison of two eval runs on the same cases: what B fixed or broke, and the cost difference.

    uv run python -m evals.routing.compare evals/routing/results/<run A> evals/routing/results/<run B>

Decisions pair on (case, size, repeat). A pair is fixed when A's outcome is wrong and
B's is correct, broken the other way round; the exact McNemar test asks whether the
fixed and broken counts differ by more than chance. The mean cost difference (B - A)
gets a bootstrap 95% interval that resamples whole cases, since a case's repeats and
sizes are not independent. Pairs with an error on either side are counted and left out.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .score import _number, _table, _write, cost, outcome  # shared with score.py on purpose

RESULTS_DIR = Path(__file__).resolve().parent / "results"
CORRECT = ("correct_route", "correct_create", "correct_ask")  # the "correct_" outcomes of score.outcome
_SAME_DATA = ("world_sha256", "cases_sha256")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.compare", description=__doc__.splitlines()[0])
    parser.add_argument("run_a", type=Path, help="baseline run folder (runs/<id> or results/<id>)")
    parser.add_argument("run_b", type=Path, help="run folder to compare with the baseline")
    parser.add_argument("--out", type=Path, help="report folder (default: results/compare-<A>-vs-<B>)")
    parser.add_argument("--resamples", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=0)
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    (meta_a, records_a), (meta_b, records_b) = load_run(args.run_a), load_run(args.run_b)
    for key in _SAME_DATA:
        if not meta_a.get(key) or meta_a.get(key) != meta_b.get(key):
            raise SystemExit(f"the runs used different data ({key}: {meta_a.get(key) or 'missing'} "
                             f"vs {meta_b.get(key) or 'missing'})")
    models = {record["model"] for record in records_a + records_b}
    if len(models) > 1:  # a design comparison within one model; across models it is confounded
        raise SystemExit(f"the runs used different models: {', '.join(sorted(models))}")
    pairs, unpaired = pair(records_a, records_b)
    if not pairs:
        raise SystemExit("no decisions pair on (case, size, repeat)")
    sizes = sorted({p["size"] for p in pairs})
    summary = {
        "a": _run_label(args.run_a, meta_a, records_a), "b": _run_label(args.run_b, meta_b, records_b),
        **{key: meta_a[key] for key in _SAME_DATA}, "resamples": args.resamples, "seed": args.seed, "unpaired": unpaired,
        "by_size": {str(size): compare([p for p in pairs if p["size"] == size], args.resamples, args.seed) for size in sizes},
    }
    summary["by_size"]["all"] = compare(pairs, args.resamples, args.seed)
    out = args.out or RESULTS_DIR / f"compare-{args.run_a.name}-vs-{args.run_b.name}"
    out.mkdir(parents=True, exist_ok=True)
    _write(out / "report.json", json.dumps(summary, indent=2) + "\n")
    _write(out / "report.md", _markdown(summary))
    print(f"{len(pairs)} pairs; report: {out / 'report.md'}")
    return 0


def load_run(run_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """A run's metadata and decisions, from runs/<id> (decisions.jsonl, run.json) or results/<id> (gzipped, report.json)."""
    plain = run_dir / "decisions.jsonl"
    text = plain.read_text(encoding="utf-8") if plain.exists() else gzip.decompress((run_dir / "decisions.jsonl.gz").read_bytes()).decode("utf-8")
    records = [json.loads(line) for line in text.splitlines() if line.strip()]
    if (run_dir / "run.json").exists():
        meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    elif (run_dir / "report.json").exists():
        meta = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))["run"]
    else:
        meta = {}
    return meta, records


def pair(records_a: List[Dict[str, Any]], records_b: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """Scored pairs on (case, size, repeat), in A's order, and the number of decisions without a partner."""
    def key(record: Dict[str, Any]) -> Tuple[str, int, int]:
        return record["case_id"], record["size"], record["repeat"]

    for records in (records_a, records_b):
        keys = [key(record) for record in records]
        if len(set(keys)) != len(keys):  # e.g. a rerun appended with the same repeat index
            raise SystemExit(f"a run has the same (case, size, repeat) twice: {sorted({k for k in keys if keys.count(k) > 1})[:3]}")
    by_key = {key(record): record for record in records_b}
    pairs = []
    for a in records_a:
        b = by_key.get(key(a))
        if b is not None:
            outcome_a, outcome_b = outcome(a), outcome(b)
            pairs.append({"case_id": a["case_id"], "size": a["size"], "a": outcome_a, "b": outcome_b,
                          "cost_a": cost(outcome_a, a["irreversible"]), "cost_b": cost(outcome_b, b["irreversible"])})
    return pairs, len(records_a) + len(records_b) - 2 * len(pairs)


def compare(pairs: List[Dict[str, Any]], resamples: int, seed: int) -> Dict[str, Any]:
    """Fixed / broken counts, McNemar p and the cost difference for pairs without an error."""
    scored = [p for p in pairs if p["cost_a"] is not None and p["cost_b"] is not None]
    fixed = sum(p["a"] not in CORRECT and p["b"] in CORRECT for p in scored)
    broken = sum(p["a"] in CORRECT and p["b"] not in CORRECT for p in scored)
    return {
        "pairs": len(pairs), "errors": len(pairs) - len(scored), "fixed": fixed, "broken": broken,
        "mcnemar_p": mcnemar_p(fixed, broken),
        "mean_cost_a": _mean([p["cost_a"] for p in scored]), "mean_cost_b": _mean([p["cost_b"] for p in scored]),
        "cost_diff": _mean([p["cost_b"] - p["cost_a"] for p in scored]),
        "cost_diff_ci95": bootstrap_ci(scored, resamples, seed),
    }


def mcnemar_p(fixed: int, broken: int) -> float:
    """Exact two-sided McNemar p: the discordant pairs as a binomial(n, 1/2) test."""
    n = fixed + broken
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(fixed, broken) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def bootstrap_ci(pairs: List[Dict[str, Any]], resamples: int, seed: int) -> Optional[Tuple[float, float]]:
    """Percentile 95% interval of the mean cost difference, resampling whole cases with replacement."""
    by_case: Dict[str, List[int]] = {}
    for p in pairs:
        by_case.setdefault(p["case_id"], []).append(p["cost_b"] - p["cost_a"])
    cases = sorted(by_case)
    if not cases:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(resamples):
        diffs = [d for case in rng.choices(cases, k=len(cases)) for d in by_case[case]]
        means.append(sum(diffs) / len(diffs))
    means.sort()
    return means[int(0.025 * resamples)], means[math.ceil(0.975 * resamples) - 1]


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _run_label(run_dir: Path, meta: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"run_id": meta.get("run_id", run_dir.name), "design": records[0]["design"] if records else None,
            "model": records[0]["model"] if records else None}


def _markdown(summary: Dict[str, Any]) -> str:
    a, b = summary["a"], summary["b"]
    rows = []
    for size, row in summary["by_size"].items():
        ci = row["cost_diff_ci95"]
        diff = _number(row["cost_diff"], 2) + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")
        rows.append([size, row["pairs"], row["errors"], row["fixed"], row["broken"], f"{row['mcnemar_p']:.3f}",
                     _number(row["mean_cost_a"], 2), _number(row["mean_cost_b"], 2), diff])
    lines = [
        f"# {b['design']} vs {a['design']}: paired comparison",
        "",
        f"A = {a['design']} (run {a['run_id']}, {a['model']}); B = {b['design']} (run {b['run_id']}, {b['model']}).",
        "",
        "Decisions pair on (case, size, repeat). Fixed: A wrong, B correct; broken: the reverse. McNemar p is "
        "the exact two-sided test on fixed vs broken; it treats every pair as independent, but one case's "
        "repeats and sizes are not, so p is too small (most of all in the \"all\" row). Judge differences by "
        "the cost interval. Cost difference is B - A (negative: B is cheaper), with a "
        f"bootstrap 95% interval over cases ({summary['resamples']} resamples, seed {summary['seed']}). Pairs "
        "with an error on either side are left out of the counts and the costs. \"all\" pools sizes; the same "
        "cases appear at every size, so it is not a larger independent sample.",
        "",
        f"world sha256 `{summary['world_sha256']}`, cases sha256 `{summary['cases_sha256']}`; "
        f"decisions without a partner: {summary['unpaired']}",
        "",
        *_table(["size", "pairs", "errors", "fixed", "broken", "McNemar p", "mean cost A", "mean cost B",
                 "B - A [95% CI]"], rows),
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
