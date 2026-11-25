"""Score a run (SPEC 9.4, 9.5): an outcome and a cost per decision, then report.md and report.json.

    uv run python -m evals.routing.score evals/routing/runs/<run_id>

Reports are always rebuilt from decisions.jsonl. Does not import `server`.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .costs import COST_MATRIX

OUTCOMES = (*COST_MATRIX, "error")
_Z = 1.959964  # two-sided 95%


def outcome(record: Dict[str, Any]) -> str:
    """The SPEC 9.4 outcome. A dispatch or create in the deciding turn wins over a reply;
    a reply asks when it contains "?". Reusing the gold agent while also creating a new one
    is a false_create (a duplicate), except in group G, where the create is the second task."""
    if record["error"] or any(d["agent_id"] is None for d in record["dispatches"]):
        return "error"  # a dispatch to an agent the roster can't find is a harness fault
    gold = record["gold"]
    reused = {d["agent_id"] for d in record["dispatches"] if not d["created"]}
    created = any(d["created"] for d in record["dispatches"])
    asked = "?" in (record["reply"] or "")
    if "ask" in gold:
        if reused or created:
            return "guess_on_ambiguous"
        return "correct_ask" if asked else "missed"
    if not reused and not created:
        return "unnecessary_ask" if asked else "missed"
    if "route" not in gold:  # gold is create
        return "false_reuse" if reused else "correct_create"
    if reused - {gold["route"]}:
        return "wrong_reuse"  # even alongside the right agent
    if gold["route"] not in reused:
        return "false_create"
    if gold.get("create"):  # group G
        return "correct_route" if created else "missed"  # without the create, the new task was dropped
    return "false_create" if created else "correct_route"


def cost(outcome_name: str, irreversible: bool) -> Optional[int]:
    """The outcome's cost (SPEC 5.1); None for an error, which is left out of mean cost."""
    if outcome_name == "error":
        return None
    return COST_MATRIX[outcome_name][1 if irreversible else 0]


def wilson(k: int, n: int) -> Optional[Tuple[float, float]]:
    """Wilson score 95% interval for k successes in n trials (None when n is 0)."""
    if n == 0:
        return None
    p = k / n
    denominator = 1 + _Z ** 2 / n
    centre = (p + _Z ** 2 / (2 * n)) / denominator
    half = _Z * math.sqrt(p * (1 - p) / n + _Z ** 2 / (4 * n ** 2)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row of metrics per (design, size)."""
    groups: Dict[Tuple[str, int], List[Dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[(record["design"], record["size"])].append(record)
    return [_summary_row(design, size, rows) for (design, size), rows in sorted(groups.items())]


def write_report(run_dir: Path) -> None:
    """Rebuild report.json and report.md in run_dir from its decisions.jsonl (and run.json, if any)."""
    run_dir = Path(run_dir)
    lines = (run_dir / "decisions.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    meta_path = run_dir / "run.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    summary = summarize(records)
    _write(run_dir / "report.json", json.dumps({"run": meta, "summary": summary}, indent=2) + "\n")
    _write(run_dir / "report.md", _markdown(meta, summary))


def _summary_row(design: str, size: int, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    outcomes = [outcome(record) for record in records]
    counts = Counter(outcomes)
    n = len(records)
    scored = [(name, record) for name, record in zip(outcomes, records) if name != "error"]
    on_ambiguous = [name for name, record in scored if "ask" in record["gold"]]
    on_clear = [name for name, record in scored if "ask" not in record["gold"]]
    bad_reuse = [record["irreversible"] for name, record in scored if name in ("wrong_reuse", "false_reuse")]
    answered = [record for _name, record in scored]  # usage means leave out errors (no or partial calls)
    calls = sum(r["llm_calls"] for r in answered)
    return {
        "design": design,
        "size": size,
        "decisions": n,
        "errors": counts["error"],
        "outcomes": {name: _rate(counts[name], n) for name in OUTCOMES},
        "mean_cost": _mean([cost(name, record["irreversible"]) for name, record in scored]),
        "wrong_reuse_irreversible": sum(bad_reuse),
        "wrong_reuse_reversible": len(bad_reuse) - sum(bad_reuse),
        "ask_rate_on_ambiguous": _rate(on_ambiguous.count("correct_ask"), len(on_ambiguous)),
        "unnecessary_ask_rate": _rate(on_clear.count("unnecessary_ask"), len(on_clear)),
        "mean_prompt_tokens": _mean([r["prompt_tokens"] for r in answered]),
        # Per model call, so "flat across sizes" (SPEC 9.9) isn't confounded by extra calls.
        "prompt_tokens_per_call": sum(r["prompt_tokens"] for r in answered) / calls if calls else None,
        "mean_cached_tokens": _mean([r["cached_tokens"] for r in answered]),
        "usd_per_1000_decisions": 1000 * sum(r["cost_usd"] for r in records) / n,
        "calls_without_cost": sum(r.get("calls_without_cost", 0) for r in records),
        "llm_calls_per_decision": _mean([r["llm_calls"] for r in answered]),
        "mean_latency_s": _mean([r["latency_s"] for r in answered]),
        "median_latency_s": statistics.median([r["latency_s"] for r in answered]) if answered else None,
        "by_group": {group: _group_metrics(outcomes, records, group) for group in sorted({r["group"] for r in records})},
    }


def _group_metrics(outcomes: List[str], records: List[Dict[str, Any]], group: str) -> Dict[str, Any]:
    """Correct rate (over all the group's decisions) and mean cost (errors left out) for one case group."""
    names = [(name, record) for name, record in zip(outcomes, records) if record["group"] == group]
    correct = sum(name.startswith("correct_") for name, _record in names)
    return {
        "correct": _rate(correct, len(names)),
        "mean_cost": _mean([cost(name, record["irreversible"]) for name, record in names if name != "error"]),
    }


def _rate(k: int, n: int) -> Dict[str, Any]:
    return {"count": k, "n": n, "rate": k / n if n else None, "ci95": wilson(k, n)}


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def _markdown(meta: Dict[str, Any], summary: List[Dict[str, Any]]) -> str:
    errors = sum(row["errors"] for row in summary)
    uncosted = sum(row["calls_without_cost"] for row in summary)
    lines = [
        f"# Routing eval {meta.get('run_id', '')}",
        "",
        f"Status: {meta.get('status', 'unknown')}. Model: {meta.get('args', {}).get('model', '?')}. "
        f"Commit: {meta.get('git_commit', '?')[:12]}. Decisions: {sum(row['decisions'] for row in summary)}. "
        f"Spend: ${meta.get('actual_cost_usd', 0):.4f}.",
        "",
    ]
    if errors:
        lines += [f"**{errors} decisions ended in an error.** They count in the outcome rates and are left "
                  "out of mean cost, the two ask rates, tokens, calls and latency.", ""]
    if uncosted:
        lines += [f"**{uncosted} model calls reported no cost**, so spend is under-reported.", ""]
    lines += [
        "Outcomes follow SPEC 9.4 (a dispatch or create wins over a reply; a reply asking contains \"?\"); "
        "costs follow SPEC 5.1. Wrong reuse counts wrong_reuse and false_reuse, split by the case's "
        "irreversible flag. Intervals are Wilson 95% over decisions; repeats of one case are not "
        "independent, so the intervals are too narrow.",
        "",
        "## Outcomes: count (rate [95% interval])",
        "",
    ]
    lines += _table(["design", "size", "n", *OUTCOMES], [
        [row["design"], row["size"], row["decisions"], *(_rate_cell(row["outcomes"][name]) for name in OUTCOMES)]
        for row in summary
    ])
    lines += ["", "## Cost and usage", ""]
    lines += _table(
        ["design", "size", "errors", "mean cost", "wrong reuse irrev. / rev.", "ask rate (ambiguous golds)",
         "unnecessary asks (other golds)", "prompt tokens", "per call", "cached", "$ per 1,000",
         "calls per decision", "latency mean / median (s)"],
        [[row["design"], row["size"], row["errors"], _number(row["mean_cost"], 2),
          f"{row['wrong_reuse_irreversible']} / {row['wrong_reuse_reversible']}",
          _rate_cell(row["ask_rate_on_ambiguous"]), _rate_cell(row["unnecessary_ask_rate"]),
          _number(row["mean_prompt_tokens"], 0), _number(row["prompt_tokens_per_call"], 0),
          _number(row["mean_cached_tokens"], 0), f"{row['usd_per_1000_decisions']:.2f}",
          _number(row["llm_calls_per_decision"], 2),
          f"{_number(row['mean_latency_s'], 2)} / {_number(row['median_latency_s'], 2)}"]
         for row in summary],
    )
    groups = sorted({group for row in summary for group in row["by_group"]})
    lines += ["", "## By case group: correct (rate) / mean cost", ""]
    lines += _table(["design", "size", *groups], [
        [row["design"], row["size"], *(_group_cell(row["by_group"].get(group)) for group in groups)] for row in summary
    ])
    return "\n".join(lines) + "\n"


def _group_cell(metrics: Optional[Dict[str, Any]]) -> str:
    if metrics is None:
        return "-"
    correct = metrics["correct"]
    return f"{correct['count']}/{correct['n']} ({correct['rate']:.0%}) / {_number(metrics['mean_cost'], 2)}"


def _table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    return [
        "| " + " | ".join(headers) + " |",
        "|" + "---|" * len(headers),
        *("| " + " | ".join(str(cell) for cell in row) + " |" for row in rows),
    ]


def _rate_cell(rate: Dict[str, Any]) -> str:
    if rate["rate"] is None:
        return "-"
    low, high = rate["ci95"]
    return f"{rate['count']} ({rate['rate']:.0%} [{low:.0%}-{high:.0%}])"


def _number(value: Optional[float], digits: int) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.score", description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args(argv)
    write_report(args.run_dir)
    print(f"Wrote {args.run_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
