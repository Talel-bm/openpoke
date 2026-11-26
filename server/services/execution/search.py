"""Ranking agents for the interaction agent's partial view and its search_agents tool (D2).

BM25 over each agent's card text, written out here rather than adding a dependency.
Deterministic: ties keep roster order.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Dict, List, Tuple

AgentRecord = Dict[str, Any]

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
# Standard BM25 constants: term-frequency saturation and length normalisation.
_K1 = 1.2
_B = 0.75


def tokenize(text: str) -> List[str]:
    """Lowercase runs of letters and digits, at least two characters long."""
    return [token for token in _TOKEN_PATTERN.findall(text.lower()) if len(token) >= 2]


def card_text(record: AgentRecord) -> str:
    """The searchable text of an agent: what its card shows."""
    parts = [record["name"], record["summary"], *record["people"], *record["emails"]]
    for draft in record["open"].get("drafts", []):
        parts.append(f'{draft.get("to") or ""} {draft.get("subject") or ""}')
    for trigger in record["open"].get("triggers", []):
        parts.append(str(trigger.get("summary") or ""))
    return " ".join(parts)


def rank(query: str, records: List[AgentRecord], limit: int) -> List[AgentRecord]:
    """Up to limit records sharing a word with query, best BM25 score first.

    Each query word counts once. No stopword list: IDF already gives words found
    in most cards (the, to) little weight.
    """
    terms = set(tokenize(query))
    if not terms or not records:
        return []
    documents = [Counter(tokenize(card_text(record))) for record in records]
    lengths = [sum(document.values()) for document in documents]
    average_length = sum(lengths) / len(lengths) or 1.0
    total = len(documents)
    idf = {}
    for term in terms:
        containing = sum(1 for document in documents if term in document)
        idf[term] = math.log(1 + (total - containing + 0.5) / (containing + 0.5))

    scored: List[Tuple[float, int]] = []
    for index, (document, length) in enumerate(zip(documents, lengths)):
        norm = _K1 * (1 - _B + _B * length / average_length)
        score = sum(idf[t] * document[t] * (_K1 + 1) / (document[t] + norm) for t in terms if t in document)
        if score > 0:
            scored.append((-score, index))
    return [records[index] for _score, index in sorted(scored)[:limit]]


def most_recent(records: List[AgentRecord], limit: int) -> List[AgentRecord]:
    """The limit most recently active records, newest first (ties keep roster order)."""
    return sorted(records, key=lambda record: record["last_active_at"], reverse=True)[:limit]


def select_view(records: List[AgentRecord], query: str, hot_size: int, k: int) -> Tuple[List[AgentRecord], int]:
    """Active agents to show and how many are hidden.

    The hot set (hot_size most recently active) comes first, then the k best
    matches for query among the rest. When every active agent fits, all are
    shown in roster order.
    """
    active = [record for record in records if record["status"] == "active"]
    if len(active) <= hot_size + k:
        return active, 0
    hot = most_recent(active, hot_size)
    hot_ids = {record["id"] for record in hot}
    shortlist = rank(query, [record for record in active if record["id"] not in hot_ids], k)
    shown = hot + shortlist
    return shown, len(active) - len(shown)


def search(records: List[AgentRecord], query: str, limit: int, include_archived: bool = False) -> List[AgentRecord]:
    """search_agents: best matches for query, or the most recently active when query has no words."""
    pool = records if include_archived else [record for record in records if record["status"] == "active"]
    if not tokenize(query):
        return most_recent(pool, limit)
    return rank(query, pool, limit)
