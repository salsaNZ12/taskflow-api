from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_ENVIRONMENTS = {"local", "test"}
INSECURE_DEFAULT_SECRET = "local-development-secret-do-not-use-in-production"  # noqa: S105


class Settings(BaseSettings):
    """Application settings, loaded from environment variables (12-factor)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TaskFlow API"
    environment: str = "local"
    debug: bool = False

    database_url: str = "postgresql+asyncpg://taskflow:taskflow@db:5432/taskflow"

    jwt_secret: str = INSECURE_DEFAULT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    metrics_token: str | None = None  # needed to read /metrics outside local (ADR-0010)

    @model_validator(mode="after")
    def _require_strong_secret_outside_local(self) -> "Settings":
        """Refuse to start in staging/production with a weak or default signing secret."""
        if self.environment not in LOCAL_ENVIRONMENTS and (
            self.jwt_secret == INSECURE_DEFAULT_SECRET or len(self.jwt_secret) < 32
        ):
            msg = "JWT_SECRET must be a random string of at least 32 characters outside local"
            raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
