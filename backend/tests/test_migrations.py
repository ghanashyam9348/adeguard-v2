from pathlib import Path

from alembic import command
from alembic.config import Config


def test_models_match_migrations(database_url: str) -> None:
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    config.attributes["database_url"] = database_url
    command.check(config)
