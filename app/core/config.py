from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables (12-factor)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TaskFlow API"
    environment: str = "local"
    debug: bool = False

    database_url: str = "postgresql+asyncpg://taskflow:taskflow@db:5432/taskflow"

    jwt_secret: str = "change-me"  # noqa: S105 - overridden via env / secrets manager
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
