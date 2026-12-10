"""Application configuration and environment settings for Insight360."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SQLITE_PATH = (PROJECT_ROOT / "data" / "insight360.db").as_posix()


class Settings(BaseSettings):
    """Central configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Insight360"
    api_prefix: str = "/api/v1"
    environment: str = "development"

    # Database: defaults to local SQLite for zero-config laptop runs;
    # set DATABASE_URL=postgresql+psycopg://user:pass@host:5432/insight360 in Docker/prod.
    database_url: str = f"sqlite:///{DEFAULT_SQLITE_PATH}"
    ai_readonly_database_url: str = ""

    # Security / Auth (JWT)
    jwt_secret_key: str = "insight360-dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # AI Assistant (Optional LLM API; deterministic grounded fallback if unset)
    llm_provider: str = "fallback"  # "gemini" | "openai" | "fallback"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    llm_model: str = "gemini-2.0-flash"

    # ML Artifacts
    ml_artifacts_dir: Path = PROJECT_ROOT / "ml" / "artifacts"
    raw_data_dir: Path = PROJECT_ROOT / "data" / "raw"

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
