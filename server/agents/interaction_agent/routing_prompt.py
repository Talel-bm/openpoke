"""Routing edits to the interaction agent's system prompt (D2).

system_prompt.md stays untouched, so D0 and D1 send upstream's prompt byte for byte.
D2 applies these (upstream text -> replacement) pairs; each upstream text must occur
exactly once, so an upstream change to the prompt fails loudly instead of silently
dropping an edit.
"""

from __future__ import annotations

from typing import List, Tuple

ROUTING_EDITS: List[Tuple[str, str]] = [
    (
        "- IMPORTANT: Your goal should be to use this tool in parallel as much as possible. If the user asks for a"
        " complicated task, split it into as much concurrent calls to `send_message_to_agent` as possible.",
        "- Use parallel calls to `send_message_to_agent` only for independent tasks. A follow-up goes to the agent"
        " that owns the work, not to a new agent.",
    ),
    (
        "- IMPORTANT: When using `send_message_to_agent`, always prefer to send messages to a relevant existing agent"
        " rather than starting a new one UNLESS the tasks can be accomplished in parallel. For instance, if an agent"
        " found an email and the user wants to reply to that email, pass this on to the original agent by referencing"
        " the existing `agent_name`. This is especially applicable for sending follow up emails and responses, where"
        " it's important to reply to the correct thread. Don't worry if the agent name is unrelated to the new task if"
        " it contains useful context.",
        "- IMPORTANT: Before creating an agent, check whether an existing agent owns the work, and send it there by"
        " `agent_id`. Reuse an agent when the task continues its work or involves the same people, threads or drafts"
        " on its card. Being able to do the task doesn't make an agent relevant. For instance, if an agent found an"
        " email and the user wants to reply to that email, send this to that agent, so it replies in the correct"
        " thread.",
    ),
    (
        "Send Message to User Tool Usage\n",
        "Agents and Routing\n"
        "\n"
        "- `<active_agents>` shows agents as cards: id, name, last active date, a summary of the work, the people"
        " and email addresses involved, and open drafts and reminders. It is a partial view: the most recently"
        " active agents plus those that best match the conversation. When agents are hidden, the last line says how"
        " many.\n"
        "- If the owner of the work may be hidden, call `search_agents(query)` with names, email addresses or"
        " subjects from the request before deciding.\n"
        "- `send_message_to_agent` only reaches existing agents. An unknown id or name returns UNKNOWN_AGENT:"
        " search, or create the agent.\n"
        "- `create_agent(name, instructions, reason)` starts an agent for work no existing agent owns. Give it a"
        " short descriptive name, and say in `reason` why no existing agent fits.\n"
        "\n"
        "Send Message to User Tool Usage\n",
    ),
]


def apply_routing_edits(prompt: str) -> str:
    """The prompt with every routing edit applied; raises ValueError if an anchor isn't found exactly once."""
    for old, new in ROUTING_EDITS:
        count = prompt.count(old)
        if count != 1:
            raise ValueError(f"routing prompt anchor found {count} times, expected once: {old[:60]!r}")
        prompt = prompt.replace(old, new)
    return prompt
