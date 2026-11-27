"""Decision gate (D3): code, not the prompt, stops a dispatch or a new agent that the evidence contradicts.

The tool handlers call it before acting. It reruns the resolver on the conversation log
(the same inputs as <routing_hints>) and returns the text of a refusal, or None to go on:

- AMBIGUOUS: a dispatch or a new agent for a request whose evidence fits several agents
  equally well. Any request, not only irreversible ones: asking costs less than guessing,
  and no word list can tell every irreversible request apart;
- REDIRECT: a dispatch to another agent than the one exact evidence points to;
- EXISTS: a new agent for work that exact evidence ties to an existing one. create_agent's
  confirmed_new overrides it, but only after this turn was refused with EXISTS.

The runtime calls begin_turn when a turn starts. Turns started by an agent's message route no
user request, so the gate lets them through.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ...config import get_settings
from ...logging_config import logger
from ...services.conversation import get_conversation_log
from ...services.execution.resolver import Candidate, latest_request, owners, resolve
from ...services.execution.roster import AgentRecord


@dataclass
class _Turn:
    message: str
    last_reply: str  # the reply before the message
    exists_refused: bool = False  # confirmed_new overrides only an EXISTS the model has read


# The user turn in progress, or None for an agent's turn. Each turn runs in its own task with its
# own copy, so messages that other turns log meanwhile don't change it; copies made within the
# turn share the one _Turn, so an EXISTS refusal is seen by the turn's later calls.
_turn_request: ContextVar[Optional[_Turn]] = ContextVar("turn_request", default=None)


def check_dispatch(agent_id: str, records: List[AgentRecord]) -> Optional[str]:
    """The refusal for sending work to agent_id, or None to dispatch."""
    candidates, close = _owners(records)
    target = next((c for c in close if c.agent_id == agent_id), None)
    # Several exact owners and the target among them: a request for several agents, not a guess
    several_targets = target is not None and all(c.exact for c in close)
    if len(close) > 1 and not several_targets:
        return _ambiguous(close)
    # A target the request points to at all (even by a name) may be one of several tasks: no redirect
    mentioned = any(c.agent_id == agent_id for c in candidates)
    if len(close) == 1 and close[0].exact and not mentioned:
        owner = close[0].agent_id
        return (
            f"REDIRECT: {owner} matches the request ({_describe(close)}). Send this to {owner}, or ask the user"
            " if you think it's different work."
        )
    return None


def check_create(records: List[AgentRecord], confirmed_new: bool = False) -> Optional[str]:
    """The refusal for creating an agent, or None to create it."""
    _candidates, close = _owners(records)
    exact = [c for c in close if c.exact]
    if len(close) > 1 and not exact:  # several exact owners: EXISTS names them all
        return _ambiguous(close)
    if not exact:
        return None
    turn = _turn_request.get()  # not None: without a turn there are no owners
    if confirmed_new and turn.exists_refused:
        logger.info(f"Gate: EXISTS overridden with confirmed_new ({_describe(exact)})")
        return None
    turn.exists_refused = True
    return (
        f"EXISTS: {_describe(exact)} already matches the request. Send the work there with"
        " send_message_to_agent, or call create_agent again with confirmed_new: true if this is new work."
    )


def begin_turn(from_user: bool) -> None:
    """Remember this turn's request; call right after its message is logged.

    The runtime logs the message and calls this with no await between, so the latest user
    message in the log is this turn's own.
    """
    if not from_user or get_settings().routing_design != "D3":
        _turn_request.set(None)
        return
    _turn_request.set(_Turn(*latest_request(list(get_conversation_log().iter_entries()))))


def _owners(records: List[AgentRecord]) -> Tuple[List[Candidate], List[Candidate]]:
    """The resolver's candidates for this turn's request and the owners among them."""
    turn = _turn_request.get()
    if turn is None:  # an agent's turn, or no turn begun
        return [], []
    settings = get_settings()
    candidates = resolve(turn.message, turn.last_reply, records, settings.name_match_threshold)
    close = owners(candidates, settings.route_min_score, settings.ambiguity_margin, settings.route_context_tiebreak)
    return candidates, close


def _ambiguous(close: List[Candidate]) -> str:
    return f"AMBIGUOUS: several agents match ({_describe(close)}). Ask the user which one before doing anything."


def _describe(candidates: List[Candidate]) -> str:
    return ", ".join(f"{c.agent_id}: {c.evidence[0]}" for c in candidates)


__all__ = ["begin_turn", "check_create", "check_dispatch"]
