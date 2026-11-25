"""Deterministic agent cards: what the interaction agent is shown about each agent.

Built from the agent's log and registry record only, with no LLM call (SPEC 4.2),
so the same history always gives the same card.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any, Dict, Iterable, List, Tuple

_SUMMARY_PART_CHARS = 160
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Up to three capitalized words after "to/with/for/from", e.g. "email to Alice Chen".
# Spans never cross a line break, so a name can't absorb the next line's first word.
_NAME_PATTERN = re.compile(r"\b(?i:to|with|for|from)[ \t]+([A-Z][A-Za-z'-]*(?:[ \t]+[A-Z][A-Za-z'-]*){0,2})")
# Capitalized words that follow those prepositions but are not people.
_NOT_NAMES = frozenset(
    """
    I Me My We Us Our You Your The A An This That These Those It All Any Each Every Do DO
    Today Tomorrow Yesterday Tonight Next Last
    Monday Tuesday Wednesday Thursday Friday Saturday Sunday
    January February March April May June July August September October November December
    Gmail Email Google Calendar
    """.split()
)

LogEntry = Tuple[str, str, str]  # (tag, timestamp, payload), as ExecutionAgentLogStore.iter_entries yields


def card_fields(entries: List[LogEntry], record: Dict[str, Any], identities: Iterable[str]) -> Dict[str, Any]:
    """Card fields for an agent, from its full log and its current record.

    people and emails only grow: names and addresses found in requests are added
    to those already recorded. Addresses in tool arguments and results reach the
    card only through the ownership hook, for the tools it covers. The user's own
    identities are never added.
    """
    requests = [payload for tag, _ts, payload in entries if tag == "agent_request"]
    responses = [payload for tag, _ts, payload in entries if tag == "agent_response"]
    timestamps = [timestamp for _tag, timestamp, _payload in entries if timestamp]
    return {
        "summary": build_summary(requests, responses),
        "request_count": len(requests),
        "last_active_at": timestamps[-1] if timestamps else record["last_active_at"],
        "people": merge_unique(record["people"], [p for r in requests for p in extract_people(r)], identities),
        "emails": merge_unique(record["emails"], [e for r in requests for e in extract_emails(r)], identities),
    }


def build_summary(requests: List[str], responses: List[str]) -> str:
    """First request | latest: latest request | last result: latest response (parts trimmed)."""
    if not requests:
        return ""
    parts = [trim(requests[0])]
    if len(requests) > 1:
        parts.append(f"latest: {trim(requests[-1])}")
    if responses:
        parts.append(f"last result: {trim(responses[-1])}")
    return " | ".join(parts)


def trim(text: str, limit: int = _SUMMARY_PART_CHARS) -> str:
    """Collapse whitespace and cut at a word boundary to at most limit characters."""
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    cut = flat[: limit - 3]
    if " " in cut:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;:-") + "..."


def extract_emails(text: str) -> List[str]:
    return [match.lower() for match in _EMAIL_PATTERN.findall(text)]


def extract_people(text: str) -> List[str]:
    """Best-effort person names: capitalized spans after to/with/for/from, cut at the first non-name word.

    Company names and other capitalized nouns also match ("from Lakeshore Mutual").
    """
    people: List[str] = []
    for span in _NAME_PATTERN.findall(text):
        words: List[str] = []
        for word in span.split():
            if word in _NOT_NAMES:
                break
            words.append(word)
            if word.endswith("'s"):  # "Alice's team": the name ends at the possessive
                break
        name = " ".join(words)
        if name.endswith("'s"):
            name = name[:-2]
        if name:
            people.append(name)
    return people


def merge_unique(existing: List[str], new: Iterable[str], identities: Iterable[str]) -> List[str]:
    """existing + new values not seen yet (case-insensitive), minus the user's identities, in first-seen order."""
    excluded = {identity.lower() for identity in identities}
    merged: List[str] = []
    seen = set()
    for value in [*existing, *new]:
        key = value.strip().lower()
        if key and key not in seen and key not in excluded:
            seen.add(key)
            merged.append(value.strip())
    return merged


def render_card(record: Dict[str, Any]) -> str:
    """One <agent> line: summary, people, emails and open items (SPEC 4.2)."""
    segments = [record["summary"].rstrip(" .") or "No requests yet"]
    if record["people"]:
        segments.append("People: " + ", ".join(record["people"]))
    if record["emails"]:
        segments.append("Emails: " + ", ".join(record["emails"]))
    open_items = _render_open_items(record["open"])
    if open_items:
        segments.append("Open: " + "; ".join(open_items))
    agent_id = escape(record["id"], quote=True)
    name = escape(record["name"], quote=True)
    last_active = escape(record["last_active_at"][:10], quote=True)
    body = escape(". ".join(segments), quote=False)
    return f'<agent id="{agent_id}" name="{name}" last_active="{last_active}">{body}</agent>'


def _render_open_items(open_items: Dict[str, Any]) -> List[str]:
    rendered: List[str] = []
    for draft in open_items.get("drafts", []):
        rendered.append(f'draft to {draft.get("to") or "?"} "{trim(draft.get("subject") or "", 80)}"')
    for trigger in open_items.get("triggers", []):
        text = f'reminder {trigger.get("trigger_id")}'
        if trigger.get("summary"):
            text += f' "{trigger["summary"]}"'
        if trigger.get("next"):
            text += f' next {trigger["next"]}'
        rendered.append(text)
    return rendered


__all__ = [
    "build_summary",
    "card_fields",
    "extract_emails",
    "extract_people",
    "merge_unique",
    "render_card",
    "trim",
]
