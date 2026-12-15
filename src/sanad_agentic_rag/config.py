"""Settings that can be changed without editing code.

Values come from, strongest first: arguments, `SANAD_*` environment variables, a `.env` file in
the working directory, then the defaults below.
"""

from pathlib import Path

from pydantic import Field, SecretStr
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


class Settings(BaseSettings):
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
    database_path: Path = Path("data/sanad.db")
    embedding_cache_path: Path = Path("data/embeddings.db")
    opensearch_url: str = "http://127.0.0.1:9200"
    embedding_base_url: str = "https://api.openai.com/v1"
    """Any OpenAI-compatible API. The texts to embed are sent to it."""
    embedding_api_key: SecretStr | None = None
    embedding_models: list[str] = ["text-embedding-3-large"]
    embedding_batch_size: int = Field(default=64, ge=1)
    """Texts per request. Lower it if the provider refuses large requests."""
    search_model: str = "text-embedding-3-large"
    """The embedding model the search index is built with and queries are embedded with."""
    search_top_k: int = Field(default=5, ge=1)
    """Results per list, ayat and hadith, unless the caller asks otherwise."""
    chat_base_url: str = "https://api.openai.com/v1"
    """Any OpenAI-compatible Chat Completions API. Questions and found texts are sent to it."""
    chat_api_key: SecretStr | None = None
    chat_model: str = "gpt-6-luna"
    chat_max_output_tokens: int = Field(default=8000, ge=256)
    """The most tokens one chat call may write, thinking included. A reasoning model that spends
    them all thinking returns nothing, so keep it generous."""
    chat_timeout: float = Field(default=60, gt=0)
    """Seconds to wait for one chat call."""
    plan_max_queries: int = Field(default=3, ge=1)
    """Search queries per source before its researcher starts: the question as asked, then the
    planner's. Each one is embedded."""
    max_tool_calls: int = Field(default=4, ge=0)
    """Tools each researcher may run after those first searches, `submit` not counted."""
    research_token_budget: int = Field(default=40_000, ge=1)
    """Chat tokens for the researchers of one question, split between them. A researcher that
    has used its share may only submit."""
    review_enabled: bool = True
    """Whether a reviewer reads both sources' selections and may ask for more searching."""
    review_model: str | None = None
    """The reviewer's chat model, at `chat_base_url`. Unset: `chat_model`. A stronger reasoning
    model can go here without changing the researchers."""
    review_max_rounds: int = Field(default=1, ge=0)
    """Times the reviewer may send researchers back for more. 0 turns the reviewer off."""
    review_max_followups: int = Field(default=2, ge=1)
    """Searches the reviewer may ask for in one round, across both sources."""
    review_token_budget: int = Field(default=20_000, ge=1)
    """Chat tokens for the follow-up researchers of one question, split between them."""
    router_base_url: str = "https://api.typesafe.ai/v1"
    """A TypeSafe System One API (Jev), at TypeSafe or a provider that serves it. Questions are
    sent to it."""
    router_api_key: SecretStr | None = None
    router_model: str = "jev-latest"
    api_key: SecretStr | None = None
    """Set to require `Authorization: Bearer <key>` on every `/api` call. Required to serve on an
    address other than this machine's."""
    allowed_hosts: str = ""
    """Comma-separated host names the REST API answers to, besides 127.0.0.1 and localhost.
    Required when serving on another address."""
    rate_limit_per_minute: int = Field(default=30, ge=1)
    """`/api` calls a client may make a minute. A client is the key when one is set, else the
    address."""
    max_concurrent_runs: int = Field(default=4, ge=1)
    """Questions answered at once, by everyone. More are turned away until one finishes."""
    daily_token_cap: int | None = Field(default=None, ge=1)
    """Chat tokens all questions may use in a day (UTC). Past it, `ask` is refused until the
    next day; search and lookups use no chat model and carry on. Unset: no cap."""
    usage_path: Path = Path("data/usage.db")
    """Where the day's tokens are counted, so that a restart does not reset them."""
    guard_horizon: bool = False
    """Screen each message with a small classifier run on this machine's CPU before the router.
    Needs the extra `guard-detector`; the model, about 675 MB, downloads on first use."""
    guard_rules: bool = False
    """NeMo Guardrails rails that need no model: text that imitates a system message is stopped,
    and an agent's tool calls are checked against the tools it was offered. Needs the extra
    `guard`."""
    guard_pii: bool = False
    """Mask emails and phone numbers in a question before any provider sees it. A
    demonstration. Needs the extra `guard-pii` and the spaCy model `en_core_web_lg` (425 MB)."""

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
