"""Interaction agent helpers for prompt construction."""

from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Dict, List

from ...config import VIEW_DESIGNS, get_settings
from ...services.conversation import get_conversation_log
from ...services.execution import get_agent_roster
from ...services.execution.cards import render_card, render_open_items
from ...services.execution.resolver import latest_request, render_hints, resolve
from ...services.execution.search import select_view
from .routing_prompt import apply_routing_edits

_prompt_path = Path(__file__).parent / "system_prompt.md"
SYSTEM_PROMPT = _prompt_path.read_text(encoding="utf-8").strip()


# Load and return the pre-defined system prompt from markdown file
def build_system_prompt() -> str:
    """Return the static system prompt for the interaction agent (upstream's in D0 and D1)."""
    design = get_settings().routing_design
    if design in VIEW_DESIGNS:
        return _routing_system_prompt(design)
    return SYSTEM_PROMPT


# Built on first use, so D0 and D1 never depend on the routing edits' anchors
@lru_cache(maxsize=None)
def _routing_system_prompt(design: str) -> str:
    return apply_routing_edits(SYSTEM_PROMPT, design)


# Build structured message with conversation history, active agents, and current turn
def prepare_message_with_history(
    latest_text: str,
    transcript: str,
    message_type: str = "user",
) -> List[Dict[str, str]]:
    """Compose a message that bundles history, roster, and the latest turn."""
    sections: List[str] = []

    sections.append(_render_conversation_history(transcript))
    sections.append(f"<active_agents>\n{_render_active_agents()}\n</active_agents>")
    if get_settings().routing_design == "D3":
        sections.extend(_render_d3_sections(message_type))
    sections.append(_render_current_turn(latest_text, message_type))

    content = "\n\n".join(sections)
    return [{"role": "user", "content": content}]


# Format conversation transcript into XML tags for LLM context
def _render_conversation_history(transcript: str) -> str:
    history = transcript.strip()
    if not history:
        history = "None"
    return f"<conversation_history>\n{history}\n</conversation_history>"


# Format currently active execution agents into XML tags for LLM awareness
def _render_active_agents() -> str:
    roster = get_agent_roster()
    roster.load()
    settings = get_settings()
    if settings.routing_design != "D0":  # D1: every agent's card; D2 and D3: a partial view
        records, hidden, archived = roster.get_records(), 0, 0
        if settings.routing_design in VIEW_DESIGNS:
            archived = sum(record["status"] == "archived" for record in records)
            records, hidden = select_view(records, _view_query(), settings.hot_set_size, settings.view_k)
        lines = [render_card(record) for record in records]
        if hidden:
            lines.append(f"{hidden} other agent{'s' if hidden != 1 else ''} not shown; use search_agents(query)")
        if archived:  # the view leaves them out and search_agents skips them by default
            lines.append(
                f"{archived} archived agent{'s' if archived != 1 else ''} not shown; "
                "use search_agents(query, include_archived=true)"
            )
        return "\n".join(lines) or "None"
    agents = roster.get_agents()

    if not agents:
        return "None"

    rendered: List[str] = []
    for agent_name in agents:
        name = escape(agent_name or "agent", quote=True)
        rendered.append(f'<agent name="{name}" />')

    return "\n".join(rendered)


# The D2 view's query: the latest message and the two entries before it. The runtime logs
# the latest message before building the prompt, so these are the log's last three entries.
def _view_query() -> str:
    entries = list(get_conversation_log().iter_entries())
    return "\n".join(payload for _tag, _timestamp, payload in entries[-3:])


# D3: every open item (even an agent's the view hides) and the resolver's hints. Hints are
# for routing a user's request, so a turn started by an agent's message gets none.
def _render_d3_sections(message_type: str) -> List[str]:
    settings = get_settings()
    records = get_agent_roster().get_records()  # _render_active_agents() has just loaded the roster
    items = render_open_items(records, settings.open_items_max)
    hints = "None"
    if message_type == "user":
        message, last_reply = latest_request(get_conversation_log().iter_entries())
        candidates = resolve(message, last_reply, records, settings.name_match_threshold)
        hints = render_hints(
            candidates, settings.route_min_score, settings.ambiguity_margin, settings.route_context_tiebreak
        )
        hints = escape(hints, quote=False)
    return [f"<open_items>\n{items}\n</open_items>", f"<routing_hints>\n{hints}\n</routing_hints>"]


# Wrap the current message in appropriate XML tags based on sender type
def _render_current_turn(latest_text: str, message_type: str) -> str:
    tag = "new_agent_message" if message_type == "agent" else "new_user_message"
    body = latest_text.strip()
    return f"<{tag}>\n{body}\n</{tag}>"
