"""Settings that can be changed without editing code.

Values come from, strongest first: arguments, `SANAD_*` environment variables, a `.env` file in
the working directory, then the defaults below.
"""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SANAD_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
    )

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
    plan_max_queries: int = Field(default=3, ge=1)
    """Search queries per source before its researcher starts: the question as asked, then the
    planner's. Each one is embedded."""
    max_tool_calls: int = Field(default=4, ge=0)
    """Tools each researcher may run after those first searches, `submit` not counted."""
    research_token_budget: int = Field(default=40_000, ge=1)
    """Chat tokens for the researchers of one question, split between them. A researcher that
    has used its share may only submit."""
    router_base_url: str = "https://api.typesafe.ai/v1"
    """A TypeSafe System One API (Jev), at TypeSafe or a provider that serves it. Questions are
    sent to it."""
    router_api_key: SecretStr | None = None
    router_model: str = "jev-latest"
