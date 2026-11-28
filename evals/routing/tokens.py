"""Offline token count of a long-lived execution agent's prompt, with and without the history limit.

    uv run python -m evals.routing.tokens --requests 10,25,50,100,200

No model calls. Writes one synthetic agent's log through the production writers,
seeded: each request has an email search and a draft, then the agent's reply. At
each point it builds the agent's system prompt with AGENT_HISTORY_LIMIT=0 (the whole
history, as upstream) and with the setting (default 10), and counts tokens with
tiktoken's cl100k_base, which only approximates Claude's tokenizer. It also reports
the log's size on disk, which grows now that tool calls are logged in full, next to
the size of the same log cut as upstream wrote it.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROUTING_DIR = Path(__file__).resolve().parent
RESULTS_DIR = ROUTING_DIR / "results"
_ENCODING = "cl100k_base"
_AGENT = "Renewal - Okafor Holdings"
_UPSTREAM_TWIN = "Upstream log - Okafor Holdings"  # same calls, logged as upstream did, for the size column
_START = datetime(2026, 1, 1, 9, 0, 0)
_WORDS = (
    "renewal quote policy premium carrier coverage certificate deadline schedule invoice "
    "liability property endorsement limit deductible broker client meeting review signed "
    "attached update confirm request details thanks regards following summary next steps"
).split()


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.routing.tokens", description=__doc__.splitlines()[0])
    parser.add_argument("--requests", default="10,25,50,100,200", help="comma-separated request counts")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=RESULTS_DIR / "tokens", help="report folder")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    points = sorted({int(item) for item in args.requests.split(",") if item.strip()})
    data_dir = tempfile.mkdtemp(prefix="openpoke-tokens-")
    os.environ["OPENPOKE_DATA_DIR"] = data_dir  # set before server is imported, as in run.py
    try:
        rows = measure(points, args.seed)
        write_report(args.out, args.seed, rows)
    finally:
        shutil.rmtree(data_dir, ignore_errors=True)
    print(f"{len(rows)} points; report: {args.out / 'report.md'}")
    return 0


def measure(points: List[int], seed: int, count: Optional[Callable[[str], int]] = None) -> List[Dict[str, Any]]:
    """Prompt tokens and log bytes after each point's number of requests (OPENPOKE_DATA_DIR must be a scratch dir).

    count defaults to tiktoken, which downloads its vocabulary on first use; tests pass their own.
    """
    from server.agents.execution_agent.agent import ExecutionAgent
    from server.config import get_settings
    from server.services.execution import get_agent_roster, get_execution_agent_logs
    from .world import frozen_clock

    if count is None:
        import tiktoken

        count = _counter(tiktoken.get_encoding(_ENCODING))
    limit = get_settings().agent_history_limit
    logs = get_execution_agent_logs()
    get_agent_roster().add_agent(_AGENT)
    rng = random.Random(seed)
    rows: List[Dict[str, Any]] = []
    with frozen_clock(_START) as clock:
        for number in range(1, max(points, default=0) + 1):
            clock.now = _START + timedelta(days=number)
            _write_request(rng, number, logs, ExecutionAgent(_AGENT))
            if number in points:
                whole = ExecutionAgent(_AGENT, conversation_limit=0).build_system_prompt_with_history()
                limited = ExecutionAgent(_AGENT, conversation_limit=limit).build_system_prompt_with_history()
                rows.append({
                    "requests": number,
                    "tokens_whole_history": count(whole),
                    "tokens_limited": count(limited),
                    "log_bytes_full": _size(logs._log_path(_AGENT)),
                    "log_bytes_upstream": _size(logs._log_path(_UPSTREAM_TWIN)),
                })
    return rows


def _counter(encoding: Any) -> Callable[[str], int]:
    return lambda text: len(encoding.encode(text))


def _write_request(rng: random.Random, number: int, logs: Any, agent: Any) -> None:
    """One request: an email search, a draft and the reply, logged by the production writers."""
    client = f"client{number % 7}@example.com"
    request = f"Request {number}: find the latest emails from {client} and draft a reply about the {_text(rng, 4)}."
    for name in (_AGENT, _UPSTREAM_TWIN):
        logs.record_request(name, request)
    search_args = json.dumps({"search_query": f"from:{client} newer_than:30d"})
    search_result = json.dumps({"status": "success", "messages": [
        {"id": _hex(rng), "threadId": _hex(rng), "from": client, "subject": _text(rng, 6), "snippet": _text(rng, 40)}
        for _ in range(5)
    ]})
    draft_args = json.dumps({"recipient_email": client, "subject": f"Re: {_text(rng, 5)}", "body": _text(rng, 80)})
    draft_result = json.dumps({"data": {"id": f"r-{_hex(rng)}", "message": {"threadId": _hex(rng)}}, "successful": True})
    response = f"Found 5 emails from {client} and drafted a reply: {_text(rng, 20)}."
    for tool, arguments, result in (("task_email_search", search_args, search_result),
                                    ("gmail_create_draft", draft_args, draft_result)):
        agent.record_tool_execution(tool, arguments, result)
        # As upstream logged tool calls: arguments cut to 200 characters, results to 500.
        logs.record_action(_UPSTREAM_TWIN, f"Calling {tool} with: {arguments[:200]}")
        logs.record_tool_response(_UPSTREAM_TWIN, tool, result[:500])
    for name in (_AGENT, _UPSTREAM_TWIN):
        logs.record_agent_response(name, response)


def _size(path: Path) -> int:
    """Bytes with LF line ends (the writers use text mode, so Windows writes CRLF)."""
    return len(path.read_bytes().replace(b"\r\n", b"\n"))


def _text(rng: random.Random, words: int) -> str:
    return " ".join(rng.choice(_WORDS) for _ in range(words))


def _hex(rng: random.Random) -> str:
    return f"{rng.getrandbits(64):016x}"


def write_report(out: Path, seed: int, rows: List[Dict[str, Any]]) -> None:
    """report.json and report.md; no timestamps, so the same seed gives the same files."""
    from server.config import get_settings

    summary = {
        "seed": seed,
        "encoding": _ENCODING,
        "agent_history_limit": get_settings().agent_history_limit,
        "rows": rows,
    }
    lines = [
        "# Execution agent prompt tokens (offline)",
        "",
        f"One synthetic agent, seed {seed}; each request = an email search, a draft and a reply.",
        f"Tokens: tiktoken {_ENCODING} (approximates Claude's tokenizer). Limit: AGENT_HISTORY_LIMIT="
        f"{summary['agent_history_limit']}; 0 = whole history (upstream).",
        "Older requests still cost one line each, so the limited prompt keeps growing, more slowly.",
        "",
        "| requests | prompt tokens, whole history | prompt tokens, limit | change | log KB, full | log KB, cut as upstream |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        change = row["tokens_limited"] / row["tokens_whole_history"] - 1
        lines.append(
            f"| {row['requests']} | {row['tokens_whole_history']:,} | {row['tokens_limited']:,} | {change:+.0%} "
            f"| {row['log_bytes_full'] / 1024:.0f} | {row['log_bytes_upstream'] / 1024:.0f} |"
        )
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
