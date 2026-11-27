"""Routing edits to the interaction agent's system prompt (D2 and D3).

system_prompt.md stays untouched, so D0 and D1 send upstream's prompt byte for byte.
D2 and D3 apply these (upstream text -> replacement) pairs, and D3 then applies its own;
each text replaced must occur exactly once, so an upstream change to the prompt fails
loudly instead of silently dropping an edit.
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


# D3 only, applied after ROUTING_EDITS and kept apart from them, so D3 can be measured without
# its own prompt text. The routing section's end (the next heading) occurs once after ROUTING_EDITS;
# each replacement keeps it at its end, so later D3 lines extend this one replacement.
_ROUTING_SECTION_END = "\nSend Message to User Tool Usage\n"
D3_EDITS: List[Tuple[str, str]] = [
    (
        _ROUTING_SECTION_END,
        "- `<open_items>` lists every agent's open drafts and active reminders. Each line starts with the id of the"
        " agent that owns the item, even when that agent is not in `<active_agents>`. When the user refers to a"
        " draft or reminder (\"send it\", \"the draft\"), send the request to the agent that owns it. If more than"
        " one item could be meant, ask the user which one.\n"
        "- `<routing_hints>` names the agents that the request's email addresses, agent ids, open drafts or"
        " people's names point to. \"Likely owner\" means one agent matches clearly: send the work there unless"
        " the request is clearly new work. \"Several owners match\" means the evidence fits more than one agent:"
        " ask the user which one before sending the work to any agent.\n"
        "- Some calls are stopped by the system, which says why; follow it. AMBIGUOUS: ask the user which agent"
        " they mean, with `send_message_to_user`, before doing anything. REDIRECT: send the work to the agent it"
        " names, or ask the user if you think it is different work. EXISTS: send the work to the agent it names,"
        " or, only if the request is clearly new work, do what the message offers (another name, or"
        " `confirmed_new: true`).\n"
        + _ROUTING_SECTION_END,
    ),
]


def apply_routing_edits(prompt: str, design: str = "D2") -> str:
    """The prompt with the design's routing edits applied; raises ValueError if an anchor isn't found exactly once."""
    edits = ROUTING_EDITS + D3_EDITS if design == "D3" else ROUTING_EDITS
    for old, new in edits:
        count = prompt.count(old)
        if count != 1:
            raise ValueError(f"routing prompt anchor found {count} times, expected once: {old[:60]!r}")
        prompt = prompt.replace(old, new)
    return prompt
