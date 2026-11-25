"""Ownership keys: which threads, messages, drafts, triggers and people an agent has acted on.

record_tool_use runs on every execution-agent tool call, before the log truncates
the arguments and result (SPEC 4.3). Results are parsed defensively: Composio
wraps Gmail resources in several envelopes (data, response_data, items, result),
so ids are found by walking the result for the resource's shape. Anything
unrecognised is ignored and logged at debug level; this never raises into the agent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from email.utils import getaddresses
from typing import Any, Callable, Dict, List, Optional, Tuple

from ...config import get_settings
from ...logging_config import logger
from .cards import merge_unique, trim
from .roster import AgentRecord, _now, get_agent_roster

_TRIGGER_SUMMARY_CHARS = 80
_MAX_SEARCH_DEPTH = 6


@dataclass
class OwnershipUpdate:
    """What one tool call adds to (or closes on) an agent's record."""

    thread_ids: List[str] = field(default_factory=list)
    message_ids: List[str] = field(default_factory=list)
    draft_ids: List[str] = field(default_factory=list)
    trigger_ids: List[int] = field(default_factory=list)
    emails: List[str] = field(default_factory=list)
    people: List[str] = field(default_factory=list)
    # (display name, address) pairs from email headers: a name is dropped with its address.
    named_addresses: List[Tuple[str, str]] = field(default_factory=list)
    open_drafts: List[Dict[str, Any]] = field(default_factory=list)
    closed_draft_ids: List[str] = field(default_factory=list)
    open_triggers: List[Dict[str, Any]] = field(default_factory=list)
    closed_trigger_ids: List[int] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not any(getattr(self, name) for name in self.__dataclass_fields__)


def record_tool_use(agent_name: str, tool_name: str, arguments: str, result: str) -> None:
    """Record ownership keys from one tool call (JSON arguments and result, untruncated)."""
    if tool_name not in _EXTRACTORS:
        return
    try:
        args = json.loads(arguments)
        parsed = json.loads(result)
    except (TypeError, ValueError):
        logger.debug(f"Ownership: unparseable {tool_name} call for '{agent_name}' ignored")
        return
    try:
        update = extract(tool_name, args if isinstance(args, dict) else {}, parsed, _now())
        if update.is_empty():
            return
        identities = get_settings().user_identities
        if not get_agent_roster().update_agent(agent_name, lambda record: apply(record, update, identities)):
            logger.warning(f"Ownership keys from {tool_name} not recorded for agent '{agent_name}'")
    except Exception as exc:  # never break the agent's run over bookkeeping
        logger.warning(f"Ownership recording failed for {tool_name} ('{agent_name}'): {exc}")


def extract(tool_name: str, args: Dict[str, Any], result: Any, now: str) -> OwnershipUpdate:
    """Ownership update for one successful tool call; empty for failures and unknown shapes."""
    extractor = _EXTRACTORS.get(tool_name)
    if extractor is None or _is_failure(result):
        return OwnershipUpdate()
    return extractor(args, result, now)


def apply(record: AgentRecord, update: OwnershipUpdate, identities: List[str]) -> None:
    """Merge update into record in place. Keys are kept when items close."""
    keys = record["keys"]
    for name in ("thread_ids", "message_ids", "draft_ids", "trigger_ids"):
        for value in getattr(update, name):
            if value not in keys[name]:
                keys[name].append(value)
    # Drop a display name together with an excluded address ("Okafor, Maya" <maya@...>);
    # merge_unique below only catches names written exactly as configured.
    excluded = {identity.lower() for identity in identities}
    named = [(name, address) for name, address in update.named_addresses if address not in excluded]
    record["emails"] = merge_unique(record["emails"], update.emails + [address for _name, address in named], identities)
    record["people"] = merge_unique(record["people"], update.people + [name for name, _address in named if name], identities)

    drafts = record["open"]["drafts"]
    for draft in update.open_drafts:
        if all(existing.get("draft_id") != draft["draft_id"] for existing in drafts):
            drafts.append(draft)
    closed = set(update.closed_draft_ids)
    record["open"]["drafts"] = [d for d in drafts if d.get("draft_id") not in closed]

    triggers = record["open"]["triggers"]
    for trigger in update.open_triggers:
        existing = next((t for t in triggers if t.get("trigger_id") == trigger["trigger_id"]), None)
        if existing is None:
            triggers.append(trigger)
        else:  # an update without a new payload keeps the old summary
            existing.update({k: v for k, v in trigger.items() if v is not None})
    closed_triggers = set(update.closed_trigger_ids)
    record["open"]["triggers"] = [t for t in triggers if t.get("trigger_id") not in closed_triggers]


# --- extractors -------------------------------------------------------------


def _create_draft(args: Dict[str, Any], result: Any, now: str) -> OwnershipUpdate:
    update = OwnershipUpdate(emails=_recipients(args))
    draft = _find(result, lambda d: isinstance(d.get("id"), str) and isinstance(d.get("message"), dict))
    thread_id = _str(draft["message"].get("threadId")) if draft else None
    thread_id = thread_id or _str(args.get("thread_id"))
    if thread_id:
        update.thread_ids.append(thread_id)
    if draft:
        update.draft_ids.append(draft["id"])
        message_id = _str(draft["message"].get("id"))
        if message_id:
            update.message_ids.append(message_id)
        update.open_drafts.append(
            {
                "draft_id": draft["id"],
                "to": _str(args.get("recipient_email")) or "",
                "subject": _str(args.get("subject")) or "",
                "created_at": now,
            }
        )
    return update


def _close_draft(args: Dict[str, Any], result: Any, now: str) -> OwnershipUpdate:
    # The draft id becomes a key even if another agent created it: keys record what
    # an agent acted on. Whether an agent may send a draft it didn't create is
    # decided by the execution guards (SPEC 5, D3), not here.
    update = _message_keys(result)
    draft_id = _str(args.get("draft_id"))
    if draft_id:
        update.draft_ids.append(draft_id)
        update.closed_draft_ids.append(draft_id)
    return update


def _reply_or_forward(args: Dict[str, Any], result: Any, now: str) -> OwnershipUpdate:
    update = _message_keys(result)
    update.emails.extend(_recipients(args))
    for key, target in (("thread_id", update.thread_ids), ("message_id", update.message_ids)):
        value = _str(args.get(key))
        if value and value not in target:
            target.append(value)
    return update


def _email_search(args: Dict[str, Any], result: Any, now: str) -> OwnershipUpdate:
    update = OwnershipUpdate()
    for email in result if isinstance(result, list) else []:
        if not isinstance(email, dict):
            continue
        message_id, thread_id = _str(email.get("id")), _str(email.get("thread_id"))
        if message_id:
            update.message_ids.append(message_id)
        if thread_id and thread_id not in update.thread_ids:
            update.thread_ids.append(thread_id)
        for display_name, address in getaddresses([_str(email.get(f)) or "" for f in ("sender", "recipient")]):
            if "@" in address:
                name = display_name.strip() if "@" not in display_name else ""
                update.named_addresses.append((name, address.lower()))
    return update


def _trigger(args: Dict[str, Any], result: Any, now: str) -> OwnershipUpdate:
    update = OwnershipUpdate()
    if not isinstance(result, dict) or not isinstance(result.get("trigger_id"), int):
        return update
    trigger_id = result["trigger_id"]
    update.trigger_ids.append(trigger_id)
    if result.get("status") == "active":
        payload = _str(args.get("payload"))
        update.open_triggers.append(
            {
                "trigger_id": trigger_id,
                "summary": trim(payload, _TRIGGER_SUMMARY_CHARS) if payload else None,
                "next": _str(result.get("next_trigger")),
            }
        )
    else:  # paused or completed: no longer an open item
        update.closed_trigger_ids.append(trigger_id)
    return update


_EXTRACTORS: Dict[str, Callable[[Dict[str, Any], Any, str], OwnershipUpdate]] = {
    "gmail_create_draft": _create_draft,
    "gmail_execute_draft": _close_draft,
    "gmail_delete_draft": _close_draft,
    "gmail_reply_to_thread": _reply_or_forward,
    "gmail_forward_email": _reply_or_forward,
    "task_email_search": _email_search,
    "createTrigger": _trigger,
    "updateTrigger": _trigger,
}


# --- helpers ----------------------------------------------------------------


def _is_failure(result: Any) -> bool:
    """Composio reports {"successful": false, "error": ...}; our tools return {"error": ...}."""
    if isinstance(result, dict):
        return result.get("successful") is False or bool(result.get("error"))
    return not isinstance(result, list)


def _message_keys(result: Any) -> OwnershipUpdate:
    """Ids of the Gmail message resource ({"id", "threadId", ...}) inside a result, if any."""
    update = OwnershipUpdate()
    message = _find(result, lambda d: isinstance(d.get("threadId"), str))
    if message:
        update.thread_ids.append(message["threadId"])
        message_id = _str(message.get("id"))
        if message_id:
            update.message_ids.append(message_id)
    return update


def _recipients(args: Dict[str, Any]) -> List[str]:
    addresses: List[str] = []
    for key in ("recipient_email", "cc", "bcc", "extra_recipients"):
        value = args.get(key)
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, str) and "@" in item:
                addresses.append(item.strip().lower())
    return addresses


def _find(obj: Any, matches: Callable[[Dict[str, Any]], bool], depth: int = 0) -> Optional[Dict[str, Any]]:
    """First dict satisfying matches, searching depth-first through nested dicts and lists."""
    if depth > _MAX_SEARCH_DEPTH:
        return None
    if isinstance(obj, dict):
        if matches(obj):
            return obj
        children: List[Any] = list(obj.values())
    elif isinstance(obj, list):
        children = obj
    else:
        return None
    for child in children:
        found = _find(child, matches, depth + 1)
        if found is not None:
            return found
    return None


def _str(value: Any) -> Optional[str]:
    return value.strip() if isinstance(value, str) and value.strip() else None


__all__ = ["OwnershipUpdate", "apply", "extract", "record_tool_use"]
