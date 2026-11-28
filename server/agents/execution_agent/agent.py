"""Execution Agent implementation."""

from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple

from ...services.execution import get_execution_agent_logs
from ...services.execution.cards import trim
from ...services.execution.log_store import render_entries
from ...services.execution.ownership import record_tool_use
from ...logging_config import logger

LogEntry = Tuple[str, str, str]  # (tag, timestamp, payload), as the log store yields them

# Upstream cut tool arguments and results before logging them, so ids and content were
# lost for good. The log now keeps them whole and the prompt shows the same lengths
# upstream logged: arguments up to 200 characters, results up to 500.
_PROMPT_ARGS_CHARS = 200
_PROMPT_RESULT_CHARS = 500


# Load system prompt template from file
_prompt_path = Path(__file__).parent / "system_prompt.md"
if _prompt_path.exists():
    SYSTEM_PROMPT_TEMPLATE = _prompt_path.read_text(encoding="utf-8").strip()
else:
    # Placeholder template - you'll replace this with actual instructions
    SYSTEM_PROMPT_TEMPLATE = """You are an execution agent responsible for completing specific tasks using available tools.

Agent Name: {agent_name}
Purpose: {agent_purpose}

Instructions:
[TO BE FILLED IN BY USER]

You have access to Gmail tools to help complete your tasks. When given instructions:
1. Analyze what needs to be done
2. Use the appropriate tools to complete the task
3. Provide clear status updates on your actions

Be thorough, accurate, and efficient in your execution."""


class ExecutionAgent:
    """Manages state and history for an execution agent."""

    # Initialize execution agent with name, conversation limits, and log store access
    def __init__(
        self,
        name: str,
        conversation_limit: Optional[int] = None
    ):
        """
        Initialize an execution agent.

        Args:
            name: Human-readable agent name (e.g., 'conversation with keith')
            conversation_limit: Requests kept in full in the prompt; older ones become one line each (None or 0 = all)
        """
        self.name = name
        self.conversation_limit = conversation_limit
        self._log_store = get_execution_agent_logs()

    # Generate system prompt template with agent name and purpose derived from name
    def build_system_prompt(self) -> str:
        """Build the system prompt for this agent."""
        agent_purpose = f"Handle tasks related to: {self.name}"

        return SYSTEM_PROMPT_TEMPLATE.format(
            agent_name=self.name,
            agent_purpose=agent_purpose
        )

    # Combine base system prompt with conversation history, applying conversation limits
    def build_system_prompt_with_history(self) -> str:
        """
        Build system prompt including agent history.

        Returns:
            System prompt with embedded history transcript
        """
        base_prompt = self.build_system_prompt()

        entries = [_bound_entry(entry) for entry in self._log_store.iter_entries(self.name)]
        if not entries:
            return base_prompt

        # Keep the last conversation_limit requests in full; each older one becomes one line.
        earlier: List[LogEntry] = []
        starts = [i for i, (tag, _ts, _payload) in enumerate(entries) if tag == "agent_request"]
        if self.conversation_limit and self.conversation_limit > 0 and len(starts) > self.conversation_limit:
            cut = starts[-self.conversation_limit]
            earlier, entries = _earlier_work(entries[:cut]), entries[cut:]

        transcript = render_entries(earlier + entries)
        return f"{base_prompt}\n\n# Execution History\n\n{transcript}"

    # Format current instruction as user message for LLM consumption
    def build_messages_for_llm(self, current_instruction: str) -> List[Dict[str, str]]:
        """
        Build message array for LLM call.

        Args:
            current_instruction: Current instruction from interaction agent

        Returns:
            List of messages in OpenRouter format
        """
        return [
            {"role": "user", "content": current_instruction}
        ]

    # Log the agent's final response to the execution log store
    def record_response(self, response: str) -> None:
        """Record agent's response to the log."""
        self._log_store.record_agent_response(self.name, response)

    # Log tool invocation and results in full; the prompt shortens them (see _bound_entry)
    def record_tool_execution(self, tool_name: str, arguments: str, result: str) -> None:
        """Record tool execution details."""
        record_tool_use(self.name, tool_name, arguments, result)
        self._log_store.record_action(self.name, f"Calling {tool_name} with: {arguments}")
        # Record the tool response
        self._log_store.record_tool_response(self.name, tool_name, result)


def _bound_entry(entry: LogEntry) -> LogEntry:
    """Shorten a tool call's arguments or result as upstream did when it logged them."""
    tag, timestamp, payload = entry
    if tag == "agent_action" and payload.startswith("Calling ") and " with: " in payload:
        head, _sep, arguments = payload.partition(" with: ")
        return tag, timestamp, f"{head} with: {_cut(arguments, _PROMPT_ARGS_CHARS)}"
    if tag == "tool_response" and ": " in payload:
        tool_name, _sep, result = payload.partition(": ")
        return tag, timestamp, f"{tool_name}: {_cut(result, _PROMPT_RESULT_CHARS)}"
    return entry


def _cut(text: str, limit: int) -> str:
    """text[:limit] counted as upstream did, on the text as logged.

    The log stores a line break as the two characters \\n and reads both those and
    real line breaks back as a line break, so counting after the read would differ.
    Tool arguments and results are JSON, which escapes its line breaks, so the cut
    falls where upstream's did.
    """
    return text.replace("\n", "\\n")[:limit].replace("\\n", "\n")


def _earlier_work(entries: List[LogEntry]) -> List[LogEntry]:
    """One entry per request: the request and its last result, trimmed.

    Tool calls are left out, so ids from older requests (a draft id, a thread id) are
    no longer in the prompt; the roster still holds them for the Gmail guards. The
    system prompt already says the history may have gaps. Entries before the first
    request are dropped.
    """
    lines: List[LogEntry] = []
    request, timestamp, result = None, "", ""
    for tag, ts, payload in entries + [("agent_request", "", "")]:  # sentinel flushes the last request
        if tag == "agent_request":
            if request is not None:
                lines.append(("earlier_request", timestamp, f"{trim(request)} | result: {trim(result) or 'none'}"))
            request, timestamp, result = payload, ts, ""
        elif tag == "agent_response":
            result = payload
    return lines
