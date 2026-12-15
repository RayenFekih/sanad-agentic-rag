"""Settings that can be changed without editing code.

Values come from, strongest first: arguments, `SANAD_*` environment variables, a `.env` file in
the working directory, then the defaults below.
"""

from pathlib import Path

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from sanad_agentic_rag.models import Effort

PRESETS: dict[Effort, dict] = {
    Effort.MINIMAL: {"plan_max_queries": 1, "search_top_k": 5},
    Effort.LOW: {
        "plan_max_queries": 1,
        "search_top_k": 5,
        "max_tool_calls": 0,
        "research_token_budget": 20_000,
        "review_enabled": False,
        "review_max_rounds": 0,
        "review_max_followups": 2,
        "review_token_budget": 20_000,
    },
    Effort.MEDIUM: {
        "plan_max_queries": 3,
        "search_top_k": 5,
        "max_tool_calls": 4,
        "research_token_budget": 40_000,
        "review_enabled": True,
        "review_max_rounds": 1,
        "review_max_followups": 2,
        "review_token_budget": 20_000,
    },
    Effort.HIGH: {
        "plan_max_queries": 5,
        "search_top_k": 10,
        "max_tool_calls": 6,
        "research_token_budget": 80_000,
        "review_enabled": True,
        "review_max_rounds": 2,
        "review_max_followups": 3,
        "review_token_budget": 40_000,
    },
}
"""What each effort level sets. The defaults of the settings are the medium values."""


class StorageSettings(BaseModel):
    database_path: Path = Path("data/sanad.db")
    embedding_cache_path: Path = Path("data/embeddings.db")
    opensearch_url: str = "http://127.0.0.1:9200"


class EmbeddingSettings(BaseModel):
    """Any OpenAI-compatible API. The texts to embed are sent to it."""

    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_api_key: SecretStr | None = None
    embedding_models: list[str] = ["text-embedding-3-large"]
    embedding_batch_size: int = Field(default=64, ge=1)
    """Texts per request. Lower it if the provider refuses large requests."""
    search_model: str = "text-embedding-3-large"
    """The model the search index is built with and queries are embedded with."""
    search_top_k: int = Field(default=5, ge=1)
    """Results per list, ayat and hadith, unless the caller asks otherwise."""


class ChatSettings(BaseModel):
    """Any OpenAI-compatible Chat Completions API. Questions and found texts are sent to it."""

    chat_base_url: str = "https://api.openai.com/v1"
    chat_api_key: SecretStr | None = None
    chat_model: str = "gpt-6-luna"
    chat_max_output_tokens: int = Field(default=8000, ge=256)
    """Thinking included: a reasoning model that spends it all thinking returns nothing."""
    chat_timeout: float = Field(default=60, gt=0)
    """Seconds to wait for one chat call."""


class RouterSettings(BaseModel):
    """A TypeSafe System One API (Jev). Questions are sent to it."""

    router_base_url: str = "https://api.typesafe.ai/v1"
    router_api_key: SecretStr | None = None
    router_model: str = "jev-latest"


class ResearchSettings(BaseModel):
    """What the planner, the researchers and the reviewer may spend. Effort levels set these."""

    plan_max_queries: int = Field(default=3, ge=1)
    """Queries per source before its researcher starts: the question, then the planner's."""
    max_tool_calls: int = Field(default=4, ge=0)
    """Tools each researcher may run after those first searches, `submit` not counted."""
    research_token_budget: int = Field(default=40_000, ge=1)
    """Shared by the researchers of one question. A researcher past its share may only submit."""
    review_enabled: bool = True
    review_model: str | None = None
    """At `chat_base_url`. Unset: `chat_model`."""
    review_max_rounds: int = Field(default=1, ge=0)
    """Times the reviewer may send researchers back for more. 0 turns the reviewer off."""
    review_max_followups: int = Field(default=2, ge=1)
    """Searches the reviewer may ask for in one round, across both sources."""
    review_token_budget: int = Field(default=20_000, ge=1)
    """Shared by the follow-up researchers of one question."""


class GuardSettings(BaseModel):
    """Optional screens, all off. Each needs its own extra; see `graph/guard.py`."""

    guard_horizon: bool = False
    """A classifier on this machine's CPU, run before the router. About 675 MB, fetched once."""
    guard_rules: bool = False
    """NeMo rails that need no model: spoofed system text, and checks on agents' tool calls."""
    guard_pii: bool = False
    """Mask emails and phone numbers before any provider sees them. Needs `en_core_web_lg`."""


class ServingSettings(BaseModel):
    """The REST API and MCP server, for callers beyond this machine."""

    api_key: SecretStr | None = None
    """If set, every `/api` call needs `Authorization: Bearer <key>`. Required off this machine."""
    allowed_hosts: str = ""
    """Comma-separated host names to answer to, besides 127.0.0.1 and localhost."""
    rate_limit_per_minute: int = Field(default=30, ge=1)
    """Per client: the key when one is set, else the address."""
    max_concurrent_runs: int = Field(default=4, ge=1)
    """Questions answered at once, by everyone."""
    daily_token_cap: int | None = Field(default=None, ge=1)
    """Chat tokens all questions may use a day (UTC). Past it only `ask` is refused. Unset: none."""
    usage_path: Path = Path("data/usage.db")


class Settings(
    StorageSettings,
    EmbeddingSettings,
    ChatSettings,
    RouterSettings,
    ResearchSettings,
    GuardSettings,
    ServingSettings,
    BaseSettings,
):
    model_config = SettingsConfigDict(
        env_prefix="SANAD_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
    )

    effort: Effort = Effort.MEDIUM
    """How much of the workflow runs; see `PRESETS`. A setting you give yourself beats the level."""

    def at(self, effort: Effort) -> "Settings":
        """These settings at an effort level.

        Each setting the level sets is filled in unless it was given explicitly, by an argument,
        the environment or a settings file: yours wins. Always call it on the settings as loaded.
        """
        effort = Effort(effort)  # A caller may pass the name of a level.
        preset = {k: v for k, v in PRESETS[effort].items() if k not in self.model_fields_set}
        return self.model_copy(update={**preset, "effort": effort})

    def resolved(self) -> "Settings":
        """The settings at their own `effort`."""
        return self.at(self.effort)
