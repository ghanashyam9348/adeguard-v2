from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO = Path(__file__).resolve().parents[3]


def with_driver(url: str) -> str:
    """Hosts hand out postgres:// or postgresql:// addresses. SQLAlchemy also needs the driver."""
    scheme, _, rest = url.partition("://")
    return f"postgresql+psycopg://{rest}" if scheme in ("postgres", "postgresql") else url


def as_dsn(url: str) -> str:
    """The form psycopg itself accepts."""
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


DatabaseUrl = Annotated[str, AfterValidator(with_driver)]


class Settings(BaseSettings):
    """Runtime configuration. Required values have no default, so a missing one fails at startup."""

    model_config = SettingsConfigDict(env_file=REPO / ".env", extra="ignore")

    database_url: DatabaseUrl
    # Only used on a developer's machine, to fill the cloud database.
    cloud_database_url: DatabaseUrl | None = None
    jwt_secret: SecretStr = Field(min_length=32)
    artifacts_dir: Path = REPO / "artifacts"
    # Where to download the models from when they are not on disk. Without it they must be there.
    models_url: str | None = None
    # 0 lets ONNX Runtime use every core it sees. It does not see container CPU limits.
    model_threads: int = 0
    # Analyses per day for all accounts together. 0 means no limit.
    daily_analyses_total: int = 0
    # How many proxies in front of the API append to X-Forwarded-For. 0 ignores the header,
    # because any client can send it.
    trusted_proxies: int = 0

    @property
    def psycopg_dsn(self) -> str:
        return as_dsn(self.database_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
