"""Tool definitions for interaction agent."""

import asyncio
import copy
import json
from dataclasses import dataclass
from typing import Any, Optional

from ...config import VIEW_DESIGNS, get_settings
from ...logging_config import logger
from ...services.conversation import get_conversation_log
from ...services.execution import get_agent_roster, get_execution_agent_logs
from ...services.execution.cards import render_card
from ...services.execution.search import search
from ..execution_agent.batch_manager import ExecutionBatchManager
from .gate import check_create, check_dispatch


@dataclass
class ToolResult:
    """Standardized payload returned by interaction-agent tools."""

    success: bool
    payload: Any = None
    user_message: Optional[str] = None
    recorded_reply: bool = False

# Tool schemas for OpenRouter
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "send_message_to_agent",
            "description": "Deliver instructions to a specific execution agent. Creates a new agent if the name doesn't exist in the roster, or reuses an existing one.",
            "parameters": {
                "type": "object",
                "properties": {
                    "agent_name": {
                        "type": "string",
                        "description": "Human-readable agent name describing its purpose (e.g., 'Vercel Job Offer', 'Email to Sharanjeet'). This name will be used to identify and potentially reuse the agent."
                    },
                    "instructions": {"type": "string", "description": "Instructions for the agent to execute."},
                },
                "required": ["agent_name", "instructions"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_message_to_user",
            "description": "Deliver a natural-language response directly to the user. Use this for updates, confirmations, or any assistant response the user should see immediately.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "Plain-text message that will be shown to the user and recorded in the conversation log.",
                    },
                },
                "required": ["message"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_draft",
            "description": "Record an email draft so the user can review the exact text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {
                        "type": "string",
                        "description": "Recipient email for the draft.",
                    },
                    "subject": {
                        "type": "string",
                        "description": "Email subject for the draft.",
                    },
                    "body": {
                        "type": "string",
                        "description": "Email body content (plain text).",
                    },
                },
                "required": ["to", "subject", "body"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wait",
            "description": "Wait silently when a message is already in conversation history to avoid duplicating responses. Adds a <wait> log entry that is not visible to the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Brief explanation of why waiting (e.g., 'Message already sent', 'Draft already created').",
                    },
                },
                "required": ["reason"],
                "additionalProperties": False,
            },
        },
    },
]

_EXECUTION_BATCH_MANAGER = ExecutionBatchManager()


# Create or reuse execution agent and dispatch instructions asynchronously
def send_message_to_agent(
    agent_name: Optional[str] = None,
    instructions: Optional[str] = None,
    agent_id: Optional[str] = None,
) -> ToolResult:
    """Send instructions to an execution agent, chosen by id (D1+) or by name."""
    if instructions is None or not (agent_id or agent_name):
        error = "Missing required arguments: instructions, and agent_id or agent_name"
        return ToolResult(success=False, payload={"error": error})

    roster = get_agent_roster()
    roster.load()
    if agent_id:  # wins over agent_name; the stored name keys the log and the dispatch
        record = roster.find_agent_by_id(agent_id)
        if record is None:
            return _unknown_agent(f"no agent with id '{agent_id}'")
        agent_name, is_new = record["name"], False
    else:
        # Matched by slug: names that share a slug share one log, so they are one agent.
        record = roster.find_agent(agent_name)
        is_new = record is None
        if is_new and get_settings().routing_design in VIEW_DESIGNS:  # only create_agent creates
            return _unknown_agent(f"no agent named '{agent_name}'")
        if is_new:
            roster.add_agent(agent_name)

    if get_settings().routing_design == "D3":
        refusal = check_dispatch(record["id"], roster.get_records())
        if refusal:
            return _refuse(refusal)
    return _dispatch(agent_name, instructions, is_new)


def _refuse(refusal: str) -> ToolResult:
    logger.info(f"Gate: {refusal}")
    return ToolResult(success=False, payload={"error": refusal})


def _unknown_agent(detail: str) -> ToolResult:
    hint = "; use search_agents or create_agent" if get_settings().routing_design in VIEW_DESIGNS else ""
    return ToolResult(success=False, payload={"error": f"UNKNOWN_AGENT: {detail}{hint}"})


# Log the request and run the agent in the background
def _dispatch(agent_name: str, instructions: str, is_new: bool) -> ToolResult:
    get_execution_agent_logs().record_request(agent_name, instructions)

    action = "Created" if is_new else "Reused"
    logger.info(f"{action} agent: {agent_name}")

    async def _execute_async() -> None:
        try:
            result = await _EXECUTION_BATCH_MANAGER.execute_agent(agent_name, instructions)
            status = "SUCCESS" if result.success else "FAILED"
            logger.info(f"Agent '{agent_name}' completed: {status}")
        except Exception as exc:  # pragma: no cover - defensive
            logger.error(f"Agent '{agent_name}' failed: {str(exc)}")

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.error("No running event loop available for async execution")
        return ToolResult(success=False, payload={"error": "No event loop available"})

    loop.create_task(_execute_async())

    return ToolResult(
        success=True,
        payload={
            "status": "submitted",
            "agent_name": agent_name,
            "new_agent_created": is_new,
        },
    )


# D2: the only way to start an agent; refuses a name an existing agent already uses
def create_agent(name: str, instructions: str, reason: str, confirmed_new: bool = False) -> ToolResult:
    """Create an execution agent and send it its first instructions."""
    if not name.strip():
        return ToolResult(success=False, payload={"error": "Missing required arguments: name"})
    roster = get_agent_roster()
    roster.load()
    existing = roster.find_agent(name)
    if existing is not None:
        error = f'EXISTS: {existing["id"]} "{existing["name"]}" already uses this name; send to it with agent_id, or choose another name'
        return ToolResult(success=False, payload={"error": error})
    if get_settings().routing_design == "D3":
        refusal = check_create(roster.get_records(), confirmed_new is True)  # only a real boolean overrides
        if refusal:
            return _refuse(refusal)
    if roster.add_agent(name) is None:
        return ToolResult(success=False, payload={"error": "Failed to create agent"})
    logger.info(f"Creating agent '{name}': {reason}")
    return _dispatch(name, instructions, True)


# D2: find agents the partial view doesn't show
def search_agents(query: str, include_archived: bool = False) -> ToolResult:
    """Return the cards of the agents that best match query."""
    roster = get_agent_roster()
    roster.load()
    found = search(roster.get_records(), query, get_settings().search_limit, include_archived)
    return ToolResult(success=True, payload={"agents": [render_card(record) for record in found]})


# Send immediate message to user and record in conversation history
def send_message_to_user(message: str) -> ToolResult:
    """Record a user-visible reply in the conversation log."""
    log = get_conversation_log()
    log.record_reply(message)

    return ToolResult(
        success=True,
        payload={"status": "delivered"},
        user_message=message,
        recorded_reply=True,
    )


# Format and record email draft for user review
def send_draft(
    to: str,
    subject: str,
    body: str,
) -> ToolResult:
    """Record a draft update in the conversation log for the interaction agent."""
    log = get_conversation_log()

    message = f"To: {to}\nSubject: {subject}\n\n{body}"

    log.record_reply(message)
    logger.info(f"Draft recorded for: {to}")

    return ToolResult(
        success=True,
        payload={
            "status": "draft_recorded",
            "to": to,
            "subject": subject,
        },
        recorded_reply=True,
    )


# Record silent wait state to avoid duplicate responses
def wait(reason: str) -> ToolResult:
    """Wait silently and add a wait log entry that is not visible to the user."""
    log = get_conversation_log()
    
    # Record a dedicated wait entry so the UI knows to ignore it
    log.record_wait(reason)
    

    return ToolResult(
        success=True,
        payload={
            "status": "waiting",
            "reason": reason,
        },
        recorded_reply=True,
    )


_AGENT_ID_PROPERTY = {
    "type": "string",
    "description": "Id of an existing agent from <active_agents> (e.g. 'a12'). The preferred way to reuse an agent; when given, agent_name is ignored.",
}


# D1+: send_message_to_agent also takes agent_id, so only instructions is required
def _schemas_with_agent_id() -> list:
    schemas = copy.deepcopy(TOOL_SCHEMAS)
    for schema in schemas:
        if schema["function"]["name"] == "send_message_to_agent":
            parameters = schema["function"]["parameters"]
            parameters["properties"] = {"agent_id": dict(_AGENT_ID_PROPERTY), **parameters["properties"]}
            parameters["required"] = ["instructions"]  # "one of id/name" isn't expressible; the handler checks
    return schemas


_VIEW_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "create_agent",
            "description": "Create a new execution agent for work no existing agent owns, and send it its first instructions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Short, descriptive name for the agent's work (e.g., 'Renewal - Alice Chen')."},
                    "instructions": {"type": "string", "description": "Instructions for the agent to execute."},
                    "reason": {"type": "string", "description": "Why no existing agent fits this work."},
                },
                "required": ["name", "instructions", "reason"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_agents",
            "description": "Search all agents, including those not shown in <active_agents>, by names, email addresses, subjects or topics. Returns their cards, best match first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Words to look for in agents' cards."},
                    "include_archived": {"type": "boolean", "description": "Also search archived agents."},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
]


# D2: send_message_to_agent no longer creates agents; create_agent and search_agents are added
def _view_schemas() -> list:
    schemas = _schemas_with_agent_id()
    for schema in schemas:
        if schema["function"]["name"] == "send_message_to_agent":
            schema["function"]["description"] = (
                "Deliver instructions to an existing execution agent, by agent_id (preferred) or exact agent_name."
                " Never creates an agent: use create_agent for new work."
            )
            schema["function"]["parameters"]["properties"]["agent_name"]["description"] = (
                "Exact name of an existing agent, as shown in <active_agents>. Ignored when agent_id is given."
            )
    return schemas + copy.deepcopy(_VIEW_TOOL_SCHEMAS)


_CONFIRMED_NEW_PROPERTY = {
    "type": "boolean",
    "description": "Set true only after an EXISTS result, when the request is new work; say why in reason.",
}


# D3: create_agent can override an EXISTS refusal
def _d3_schemas() -> list:
    schemas = _view_schemas()
    for schema in schemas:
        if schema["function"]["name"] == "create_agent":
            schema["function"]["parameters"]["properties"]["confirmed_new"] = dict(_CONFIRMED_NEW_PROPERTY)
    return schemas


# Return predefined tool schemas for LLM function calling
def get_tool_schemas():
    """Return OpenAI-compatible tool schemas (upstream's, unchanged, in D0)."""
    design = get_settings().routing_design
    if design == "D0":
        return TOOL_SCHEMAS
    if design in VIEW_DESIGNS:
        return _d3_schemas() if design == "D3" else _view_schemas()
    return _schemas_with_agent_id()


# Route tool calls to appropriate handlers with argument validation and error handling
def handle_tool_call(name: str, arguments: Any) -> ToolResult:
    """Handle tool calls from interaction agent."""
    try:
        if isinstance(arguments, str):
            args = json.loads(arguments) if arguments.strip() else {}
        elif isinstance(arguments, dict):
            args = arguments
        else:
            return ToolResult(success=False, payload={"error": "Invalid arguments format"})

        if name == "send_message_to_agent":
            return send_message_to_agent(**args)
        if name == "send_message_to_user":
            return send_message_to_user(**args)
        if name == "send_draft":
            return send_draft(**args)
        if name == "wait":
            return wait(**args)
        if get_settings().routing_design in VIEW_DESIGNS:
            if name == "create_agent":
                return create_agent(**args)
            if name == "search_agents":
                return search_agents(**args)

        logger.warning("unexpected tool", extra={"tool": name})
        return ToolResult(success=False, payload={"error": f"Unknown tool: {name}"})
    except json.JSONDecodeError:
        return ToolResult(success=False, payload={"error": "Invalid JSON"})
    except TypeError as exc:
        return ToolResult(success=False, payload={"error": f"Missing required arguments: {exc}"})
    except Exception as exc:  # pragma: no cover - defensive
        logger.error("tool call failed", extra={"tool": name, "error": str(exc)})
        return ToolResult(success=False, payload={"error": "Failed to execute"})
