"""Run the routing eval: estimate the cost, refuse over budget, run each case, write decisions.

    uv run python -m evals.routing.run --design D0 --split dev --sizes 25,400 --repeats 2

`server` binds its data dir, user identities and routing design at import time, so
main() sets all three before importing anything under server/ (the harness and the
world builder).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .cases import SPLITS, load_cases
from .score import write_report

ROUTING_DIR = Path(__file__).resolve().parent
WORLD_PATH = ROUTING_DIR / "fixtures" / "world.json"
CASES_PATH = ROUTING_DIR / "cases" / "cases.jsonl"
RUNS_DIR = ROUTING_DIR / "runs"
SPEND_PATH = ROUTING_DIR / "SPEND.md"
DESIGNS = ("D0", "D1", "D2", "D3")
DEFAULT_MODEL = "anthropic/claude-haiku-5.5"
FROZEN_TAGS = {"test": "frozen-test", "test2": "frozen-test2"}  # each test split runs once, on its tag
TRANSPORT_ERROR_LIMIT = 10  # in a row: the network or provider is down, not the model
_SPEND_HEADER = (
    "# Eval spend\n\nOne row per live run, written by evals/routing/run.py.\n\n"
    "| date | run | design | split | sizes | repeats | model | decisions | estimate USD | actual USD |\n"
    "|---|---|---|---|---|---|---|---|---|---|\n"
)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.run", description=__doc__.splitlines()[0])
    parser.add_argument("--design", choices=DESIGNS, required=True)
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--sizes", type=lambda text: [int(s) for s in text.split(",")], default=[25, 400])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-cost", type=float, default=3.0, help="USD; refuse to start above this estimate")
    parser.add_argument("--price-in", type=float, help="USD per million prompt tokens (if OpenRouter lists none)")
    parser.add_argument("--price-out", type=float, help="USD per million completion tokens")
    parser.add_argument("--dry-run", action="store_true", help="print the estimate and stop")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if args.split in FROZEN_TAGS:
        require_frozen_commit(args.split)
    cases = [case for case in load_cases(CASES_PATH) if case.split == args.split]
    if not cases:
        raise SystemExit(f"no {args.split} cases in {CASES_PATH}")
    identities = json.loads(WORLD_PATH.read_text(encoding="utf-8-sig"))["user"]["identities"]
    data_dir = tempfile.mkdtemp(prefix="openpoke-eval-")
    os.environ["OPENPOKE_DATA_DIR"] = data_dir
    os.environ["USER_IDENTITIES"] = ",".join(identities)
    os.environ["ROUTING_DESIGN"] = args.design
    try:
        return _run(args, cases)
    finally:
        shutil.rmtree(data_dir, ignore_errors=True)


def _run(args: argparse.Namespace, cases: List[Any]) -> int:
    from . import harness  # imports server: only after the environment is set
    from .world import load_world
    from server.config import get_settings

    design = get_settings().routing_design
    if design != args.design:  # server was imported before main() set ROUTING_DESIGN
        raise SystemExit(f"server runs routing design {design}, not --design {args.design}")
    world = load_world(WORLD_PATH)
    prices = resolve_prices(args, harness.fetch_prices)
    estimate = harness.estimate_cost(world, cases, args.sizes, args.repeats, prices)
    total = print_estimate(estimate)
    if total > args.max_cost:
        print(f"Refusing to start: estimate ${total:.2f} is above --max-cost ${args.max_cost:.2f}.")
        return 1
    if args.dry_run:
        return 0
    if not get_settings().openrouter_api_key:
        raise SystemExit("OPENROUTER_API_KEY is not set (environment or .env).")

    run_id = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{args.design}-{args.split}"
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True)
    meta = {
        "run_id": run_id, "args": vars(args), "status": "aborted", "started_at": _now(),
        "git_commit": _git("rev-parse", "HEAD"), "git_dirty": bool(_git("status", "--porcelain")),
        "world_sha256": _sha256(WORLD_PATH), "cases_sha256": _sha256(CASES_PATH), "seed": 0,
        "prices_usd_per_token": prices, "estimate_usd": round(total, 4),
        "thresholds": {name: getattr(get_settings(), name)  # D3's hints and gate
                       for name in ("route_min_score", "ambiguity_margin", "name_match_threshold", "route_context_tiebreak")},
    }
    decisions, actual, transport_errors = 0, 0.0, 0
    try:
        with (run_dir / "decisions.jsonl").open("w", encoding="utf-8", newline="\n") as out:
            for size in args.sizes:
                for case in cases:
                    for repeat in range(args.repeats):
                        result = harness.run_case(world, case, size, args.model)
                        record = {"run_id": run_id, "design": args.design, "model": args.model, "size": size,
                                  "case_id": case.id, "group": case.group, "split": case.split, "repeat": repeat,
                                  "gold": case.gold, "irreversible": case.irreversible, **result}
                        out.write(json.dumps(record) + "\n")
                        out.flush()
                        decisions, actual = decisions + 1, actual + result["cost_usd"]
                        print(f"{size:>5} {case.id:<8} r{repeat} {_summary(result)}  ${result['cost_usd']:.4f}")
                        if decisions == 1 and result["error"]:
                            raise SystemExit(f"First decision failed ({result['error']}); check the model and key.")
                        transport_errors = transport_errors + 1 if result["transport_error"] else 0
                        if transport_errors >= TRANSPORT_ERROR_LIMIT:
                            raise SystemExit(f"Stopped: {transport_errors} transport errors in a row.")
                        if actual > args.max_cost:
                            raise SystemExit(f"Stopped: spend ${actual:.2f} passed --max-cost ${args.max_cost:.2f}.")
        meta["status"] = "complete"
    finally:
        meta.update(finished_at=_now(), decisions=decisions, actual_cost_usd=round(actual, 4))
        (run_dir / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        append_spend(meta, args)
        if decisions:
            try:  # never hide why the run stopped; `python -m evals.routing.score` rebuilds it
                write_report(run_dir)
            except Exception as exc:
                print(f"Report not written: {exc}")
    print(f"{decisions} decisions, ${actual:.4f}; report: {run_dir / 'report.md'}")
    return 0


def require_frozen_commit(split: str = "test") -> None:
    """A test split runs once, on a clean checkout of its frozen tag.

    SPEND.md and results/ are left out of the check: each design's run writes them, and
    all designs run on the same frozen commit.
    """
    changes = _git("status", "--porcelain", "--", ":/", ":(top,exclude)evals/routing/SPEND.md",
                   ":(top,exclude)evals/routing/results")
    tag = FROZEN_TAGS[split]
    if tag not in _git("tag", "--points-at", "HEAD").split() or changes:
        raise SystemExit(f"split={split} runs only on a clean checkout of the '{tag}' tag.")


def resolve_prices(args: argparse.Namespace, fetch: Any) -> Tuple[float, float]:
    """USD per token: from the flags if given, else OpenRouter's model list."""
    if args.price_in is not None and args.price_out is not None:
        return args.price_in / 1e6, args.price_out / 1e6
    prices = fetch(args.model)
    if prices is None:
        raise SystemExit(f"No price for {args.model} in OpenRouter's model list; pass --price-in and --price-out.")
    return prices


def print_estimate(estimate: Dict[int, Dict[str, float]]) -> float:
    print("size  prompt tokens  decisions  estimate USD")
    for size, row in estimate.items():
        print(f"{size:>4}  {row['prompt_tokens']:>13}  {row['decisions']:>9}  {row['cost_usd']:>12.4f}")
    total = sum(row["cost_usd"] for row in estimate.values())
    calls = next(iter(estimate.values()))["calls_per_decision"]
    print(f"total estimate: ${total:.4f} (no cache discount; ~{calls} model calls per decision assumed)")
    return total


def append_spend(meta: Dict[str, Any], args: argparse.Namespace) -> None:
    if not SPEND_PATH.exists():
        SPEND_PATH.write_text(_SPEND_HEADER, encoding="utf-8", newline="\n")
    sizes = ",".join(str(size) for size in args.sizes)
    row = (f"| {meta['started_at'][:10]} | {meta['run_id']} | {args.design} | {args.split} | {sizes} | {args.repeats} "
           f"| {args.model} | {meta['decisions']} | {meta['estimate_usd']:.2f} | {meta['actual_cost_usd']:.4f} |\n")
    with SPEND_PATH.open("a", encoding="utf-8", newline="\n") as spend:  # LF on every platform
        spend.write(row)


def _summary(result: Dict[str, Any]) -> str:
    if result["error"]:
        return f"ERROR {result['error'][:80]}"
    if result["dispatches"]:
        return " ".join(f"{d['agent_id']}{'(new)' if d['created'] else ''}" for d in result["dispatches"])
    return f"reply: {result['reply'][:80]!r}"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=ROUTING_DIR).stdout.strip()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


if __name__ == "__main__":
    raise SystemExit(main())
