"""Settings that can be changed without editing code.

Values come from, strongest first: arguments, `SANAD_*` environment variables, a `.env` file in
the working directory, then the defaults below.
"""

from pathlib import Path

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
