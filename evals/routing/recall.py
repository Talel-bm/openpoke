"""Offline recall of D2's agent view and search, and of D3's routing hints: is the gold agent there?

    uv run python -m evals.routing.recall --split dev --sizes 25,100,400,1600

No model calls. For each roster size and case, installs the world, logs the case
message as the runtime would, then checks whether every gold agent is in the partial
view the interaction agent would be shown, and in the first SEARCH_LIMIT results of
search_agents with the case message as the query (a stand-in for the model's query), and
whether D3's routing hints name exactly the gold agents (thresholds from the settings).
Cases whose gold is only a new agent have nothing to find and are skipped.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import run
from .cases import SPLITS, Case, load_cases
from .score import _rate, _rate_cell, _table, _write  # shared with score.py on purpose: same rates and tables

RESULTS_DIR = run.ROUTING_DIR / "results"
CHECKS = ("view", "search", "hints")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.recall", description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--sizes", type=lambda text: [int(s) for s in text.split(",")], default=[25, 100, 400, 1600])
    parser.add_argument("--out", type=Path, help="report folder (default: results/recall-<split>)")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if args.split in run.FROZEN_TAGS:
        run.require_frozen_commit(args.split)
    cases = [case for case in load_cases(run.CASES_PATH) if case.split == args.split and case.gold_agents]
    if not cases:
        raise SystemExit(f"no {args.split} cases with a gold agent in {run.CASES_PATH}")
    identities = json.loads(run.WORLD_PATH.read_text(encoding="utf-8-sig"))["user"]["identities"]
    data_dir = tempfile.mkdtemp(prefix="openpoke-recall-")
    os.environ["OPENPOKE_DATA_DIR"] = data_dir  # set before server is imported, as in run.py
    os.environ["USER_IDENTITIES"] = ",".join(identities)
    try:
        from .world import load_world  # imports server

        rows = measure(load_world(run.WORLD_PATH), cases, args.sizes)
        out = args.out or RESULTS_DIR / f"recall-{args.split}"
        write_report(out, args.split, rows)
    finally:
        shutil.rmtree(data_dir, ignore_errors=True)
    print(f"{len(rows)} checks; report: {out / 'report.md'}")
    return 0


def measure(world: Dict[str, Any], cases: List[Case], sizes: List[int]) -> List[Dict[str, Any]]:
    """One row per (size, case): whether all gold agents are in the view and in the search results."""
    from server.agents.interaction_agent.agent import _view_query
    from server.config import get_settings
    from server.services.conversation import get_conversation_log
    from server.services.execution import get_agent_roster
    from server.services.execution.resolver import latest_request, owners, resolve
    from server.services.execution.search import search, select_view

    from .world import install

    settings = get_settings()
    rows = []
    for size in sizes:
        for case in cases:
            install(world, size, case.history_variant)
            get_conversation_log().record_user_message(case.message)  # the runtime logs it before the prompt
            records = get_agent_roster().get_records()
            shown, _hidden = select_view(records, _view_query(), settings.hot_set_size, settings.view_k)
            found = search(records, case.message, settings.search_limit)
            message, last_reply = latest_request(get_conversation_log().iter_entries())
            candidates = resolve(message, last_reply, records, settings.name_match_threshold)
            hinted = owners(candidates, settings.route_min_score, settings.ambiguity_margin, settings.route_context_tiebreak)
            gold = set(case.gold_agents)
            rows.append({
                "size": size, "case_id": case.id, "group": case.group,
                "view": gold <= {record["id"] for record in shown},
                "search": gold <= {record["id"] for record in found},
                "hints": gold == {candidate.agent_id for candidate in hinted},
            })
    return rows


def write_report(out: Path, split: str, rows: List[Dict[str, Any]]) -> None:
    """report.json and report.md; no timestamps, so the same inputs give the same files."""
    from server.config import get_settings

    settings = get_settings()
    sizes = sorted({row["size"] for row in rows})
    groups = sorted({row["group"] for row in rows})
    summary = {
        "split": split,
        "settings": {"hot_set_size": settings.hot_set_size, "view_k": settings.view_k, "search_limit": settings.search_limit,
                     "route_min_score": settings.route_min_score, "ambiguity_margin": settings.ambiguity_margin},
        "world_sha256": run._sha256(run.WORLD_PATH), "cases_sha256": run._sha256(run.CASES_PATH),
        "by_size": {size: _rates([r for r in rows if r["size"] == size]) for size in sizes},
        "by_group": {group: {size: _rates([r for r in rows if r["size"] == size and r["group"] == group])
                             for size in sizes} for group in groups},
        "misses": {size: {check: [r["case_id"] for r in rows if r["size"] == size and not r[check]]
                          for check in CHECKS} for size in sizes},
    }
    out.mkdir(parents=True, exist_ok=True)
    _write(out / "report.json", json.dumps(summary, indent=2) + "\n")
    _write(out / "report.md", _markdown(summary, sizes, groups))


def _rates(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {check: _rate(sum(row[check] for row in rows), len(rows)) for check in CHECKS}


def _markdown(summary: Dict[str, Any], sizes: List[int], groups: List[str]) -> str:
    s = summary["settings"]
    lines = [
        f"# Recall of D2's agent view and search, and D3's routing hints ({summary['split']} split)",
        "",
        f"Each column counts the cases where every gold agent is in that list: the view (HOT_SET_SIZE "
        f"{s['hot_set_size']} + VIEW_K {s['view_k']}) or the first {s['search_limit']} search results. Cases "
        "whose gold is only a new agent are skipped. The hints column counts the cases where D3's routing "
        f"hints name exactly the gold agents (ROUTE_MIN_SCORE {s['route_min_score']}, AMBIGUITY_MARGIN "
        f"{s['ambiguity_margin']}): one likely owner for a route, all of them for an ask. Intervals are Wilson "
        "95%, wide at these sample sizes. No model calls.",
        "",
        "What this does and doesn't measure:",
        "",
        "- Filler agents share no words with the target agents by construction, so the ranking only has to "
        "separate targets from each other. These rates are an upper bound, and flat rates across sizes say "
        "little about how recall falls as the roster grows. It is a check that the view and search work, "
        "not evidence that they scale.",
        "- Fillers' last activity is spread over the whole period, so with fillers in the roster the hot set "
        "is mostly fillers; a target is in it only when the case's history made it active just before the "
        "message.",
        "- The search query is the case message, a stand-in for the query the model would write. A message "
        "with no searchable words (\"Yep, send it.\") can only be reached through the hot set.",
        "",
        f"world sha256 `{summary['world_sha256']}`, cases sha256 `{summary['cases_sha256']}`",
        "",
        *_table(["size", "cases", "in view", "in search results", "hints exact"],
                [[size, summary["by_size"][size]["view"]["n"],
                  *(_rate_cell(summary["by_size"][size][check]) for check in CHECKS)] for size in sizes]),
        "",
        "## By group (in view | in search results | hints exact)",
        "",
        *_table(["group", *map(str, sizes)],
                [[group, *(_counts(summary["by_group"][group][size]) for size in sizes)] for group in groups]),
        "",
        "## Misses",
        "",
        *(f"- {size} agents: " + "; ".join(f"{check} {', '.join(m[check]) or '-'}" for check in CHECKS)
          for size, m in summary["misses"].items()),
    ]
    return "\n".join(lines) + "\n"


def _counts(rates: Dict[str, Any]) -> str:
    return " \\| ".join(f"{rates[check]['count']}/{rates[check]['n']}" for check in CHECKS)


if __name__ == "__main__":
    raise SystemExit(main())
