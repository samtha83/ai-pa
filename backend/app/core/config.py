from pathlib import Path
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    APP_ENV: str = "development"
    FRONTEND_ORIGIN: str = "http://localhost:3000"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]
    API_PREFIX: str = "/api/v1"
    APP_VERSION: str = "0.1.0"
    DATABASE_URL: str = f"sqlite:///{PROJECT_ROOT / 'data' / 'local.db'}"
    SESSION_SECRET: str = "local-dev-secret"
    TRANSCRIPT_UPLOAD_DIR: str = str(
        Path(__file__).resolve().parents[3] / "data" / "uploads" / "transcripts"
    )
    MAX_TRANSCRIPT_UPLOAD_BYTES: int = 10 * 1024 * 1024
    MAX_MULTIPART_ENVELOPE_BYTES: int = 64 * 1024
    ALLOWED_TRANSCRIPT_EXTENSIONS: list[str] = ["txt", "md", "vtt"]
    MAX_SUMMARY_SOURCE_CHARACTERS: int = 100_000
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4o"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def resolve_relative_sqlite_database_url(cls, value: str) -> str:
        prefix = "sqlite:///"
        if value.startswith(prefix) and not value.startswith("sqlite:////"):
            database_path = value.removeprefix(prefix)
            if database_path != ":memory:":
                return f"sqlite:///{(PROJECT_ROOT / database_path).resolve()}"
        return value

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
