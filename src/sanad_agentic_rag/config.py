"""Settings that can be changed without editing code.

Values come from, strongest first: arguments, `SANAD_*` environment variables, a `.env` file in
the working directory, then the defaults below.
"""

from pathlib import Path

from pydantic import SecretStr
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
    api_base_url: str = "https://api.tunai.tn/v1"
    """Any OpenAI-compatible API. The texts to embed are sent to it."""
    api_key: SecretStr | None = None
    embedding_models: list[str] = ["text-embedding-3-large", "BAAI/bge-m3"]
