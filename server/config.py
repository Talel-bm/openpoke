"""Simplified configuration management."""

import os
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


def _load_env_file() -> None:
    """Load .env from root directory if present."""
    env_path = Path(__file__).parent.parent / ".env"
    if not env_path.is_file():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key, value = stripped.split("=", 1)
                key, value = key.strip(), value.strip().strip("'\"")
                if key and value and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        pass


_load_env_file()


DEFAULT_APP_NAME = "OpenPoke Server"
DEFAULT_APP_VERSION = "0.3.0"

# Routing designs for the interaction agent. D0 is upstream behaviour.
ROUTING_DESIGNS = ("D0", "D1", "D2", "D3")
# Designs with a partial agent view, search_agents and create_agent (no silent creation).
VIEW_DESIGNS = ("D2", "D3")


def _env_int(name: str, fallback: int) -> int:
    try:
        return int(os.getenv(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback


def _env_float(name: str, fallback: float) -> float:
    try:
        return float(os.getenv(name, str(fallback)))
    except (TypeError, ValueError):
        return fallback


class Settings(BaseModel):
    """Application settings with lightweight env fallbacks."""

    # App metadata
    app_name: str = Field(default=DEFAULT_APP_NAME)
    app_version: str = Field(default=DEFAULT_APP_VERSION)

    # Server runtime
    server_host: str = Field(default=os.getenv("OPENPOKE_HOST", "0.0.0.0"))
    server_port: int = Field(default=_env_int("OPENPOKE_PORT", 8001))

    # LLM model selection
    interaction_agent_model: str = Field(default="anthropic/claude-sonnet-4")
    execution_agent_model: str = Field(default="anthropic/claude-sonnet-4")
    execution_agent_search_model: str = Field(default="anthropic/claude-sonnet-4")
    summarizer_model: str = Field(default="anthropic/claude-sonnet-4")
    email_classifier_model: str = Field(default="anthropic/claude-sonnet-4")

    # Credentials / integrations
    openrouter_api_key: Optional[str] = Field(default=os.getenv("OPENROUTER_API_KEY"))
    composio_gmail_auth_config_id: Optional[str] = Field(default=os.getenv("COMPOSIO_GMAIL_AUTH_CONFIG_ID"))
    composio_api_key: Optional[str] = Field(default=os.getenv("COMPOSIO_API_KEY"))

    # HTTP behaviour
    cors_allow_origins_raw: str = Field(default=os.getenv("OPENPOKE_CORS_ALLOW_ORIGINS", "*"))
    enable_docs: bool = Field(default=os.getenv("OPENPOKE_ENABLE_DOCS", "1") != "0")
    docs_url: Optional[str] = Field(default=os.getenv("OPENPOKE_DOCS_URL", "/docs"))

    # Summarisation controls
    conversation_summary_threshold: int = Field(default=100)
    conversation_summary_tail_size: int = Field(default=10)

    # Agent registry: the user's own email addresses and names (comma-separated),
    # never recorded as an agent's people or emails (they appear in every email search).
    user_identities_raw: str = Field(default=os.getenv("USER_IDENTITIES", ""))

    # Routing design: D0 = upstream (agent names only), D1 = every agent's card,
    # D2 = cards of the hot set and the best matches, plus search_agents and create_agent;
    # D3 (default) = D2 plus every agent's open items, routing hints and the dispatch gate.
    # D2 and D3 also guard sending, deleting and replying in Gmail; ROUTING_DESIGN=D0 restores upstream.
    routing_design: str = Field(default=os.getenv("ROUTING_DESIGN") or "D3", validate_default=True)

    @field_validator("routing_design")
    @classmethod
    def _check_routing_design(cls, value: str) -> str:
        design = value.strip().upper()
        if design not in ROUTING_DESIGNS:
            raise ValueError(f"ROUTING_DESIGN must be one of {', '.join(ROUTING_DESIGNS)}, got {value!r}")
        return design

    # D2 view: agents always shown (most recently active), best matches added, search results.
    hot_set_size: int = Field(default=_env_int("HOT_SET_SIZE", 3))
    view_k: int = Field(default=_env_int("VIEW_K", 8))
    search_limit: int = Field(default=_env_int("SEARCH_LIMIT", 10))
    # D3: lines in the <open_items> block (every agent's open drafts and reminders).
    open_items_max: int = Field(default=_env_int("OPEN_ITEMS_MAX", 12))
    # D3 resolver: an agent is a likely owner from this score up; owners closer than the margin
    # can't be told apart. Placeholders until tuned on the dev split.
    route_min_score: float = Field(default=_env_float("ROUTE_MIN_SCORE", 0.5))
    ambiguity_margin: float = Field(default=_env_float("AMBIGUITY_MARGIN", 0.15))
    # D3.1, added after the first test split: a tie on names goes to the one owner the request's
    # other words (or the last reply's names) point to. On by default since the second test split;
    # "0" or "false" turns it off (D3 as first tested).
    route_context_tiebreak: bool = Field(
        default=os.getenv("ROUTE_CONTEXT_TIEBREAK", "").strip().lower() not in ("0", "false")
    )
    # Similarity (difflib ratio) from which a word in a request matches a word of a person's name.
    name_match_threshold: float = Field(default=_env_float("NAME_MATCH_THRESHOLD", 0.8))

    # Execution agents: requests kept in full in an agent's prompt; older ones become one line
    # each. 0 loads the whole history (upstream).
    agent_history_limit: int = Field(default=_env_int("AGENT_HISTORY_LIMIT", 10))
    # Agents idle this many days, with no open drafts or reminders, are archived after a run:
    # hidden from the D2/D3 view (D0 and D1 still list them), still found by search and by their
    # keys. 0 never archives (upstream).
    archive_after_days: int = Field(default=_env_int("ARCHIVE_AFTER_DAYS", 30))
    # Results of the agents one interaction-agent turn started go back together if they finish
    # within this many seconds; later ones go back one by one as they finish. 0 keeps one global
    # batch that waits for every agent (upstream).
    batch_soft_deadline_seconds: float = Field(default=_env_float("BATCH_SOFT_DEADLINE_SECONDS", 10.0))

    @property
    def cors_allow_origins(self) -> List[str]:
        """Parse CORS origins from comma-separated string."""
        if self.cors_allow_origins_raw.strip() in {"", "*"}:
            return ["*"]
        return [origin.strip() for origin in self.cors_allow_origins_raw.split(",") if origin.strip()]

    @property
    def resolved_docs_url(self) -> Optional[str]:
        """Return documentation URL when docs are enabled."""
        return (self.docs_url or "/docs") if self.enable_docs else None

    @property
    def user_identities(self) -> List[str]:
        """Parse the user's own addresses and names from a comma-separated string."""
        return [item.strip() for item in self.user_identities_raw.split(",") if item.strip()]

    @property
    def summarization_enabled(self) -> bool:
        """Flag indicating conversation summarisation is active."""
        return self.conversation_summary_threshold > 0


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
