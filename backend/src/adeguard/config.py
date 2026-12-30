from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime configuration. Required values have no default, so a missing one fails at startup."""

    model_config = SettingsConfigDict(env_file=REPO / ".env", extra="ignore")

    database_url: str
    jwt_secret: SecretStr = Field(min_length=32)
    artifacts_dir: Path = REPO / "artifacts"
    # How many proxies in front of the API append to X-Forwarded-For. 0 ignores the header,
    # because any client can send it.
    trusted_proxies: int = 0

    @property
    def psycopg_dsn(self) -> str:
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
