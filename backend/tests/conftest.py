import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from psycopg import sql
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

BACKEND = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND.parent / ".env")
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["TRUSTED_PROXIES"] = "1"
os.environ.setdefault("DATABASE_URL", os.environ["TEST_DATABASE_URL"])


def recreate_database(url: str) -> str:
    """Drop and rebuild a dedicated test database from the real migrations."""
    parsed = make_url(url)
    name = parsed.database or ""
    if not name.endswith("_test"):
        raise ValueError("The database name must end in _test, because it gets dropped")

    admin = parsed.set(drivername="postgresql", database="postgres")
    with psycopg.connect(admin.render_as_string(False), autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

    config = Config(BACKEND / "alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return url


@pytest.fixture(scope="session")
def database_url() -> str:
    return recreate_database(os.environ["TEST_DATABASE_URL"])


@pytest.fixture
def conn(database_url: str) -> Iterator[psycopg.Connection]:
    dsn = make_url(database_url).set(drivername="postgresql").render_as_string(False)
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute(
            "TRUNCATE reports, vaccines, symptoms, clusters, ingestion_runs, users,"
            " model_versions, rate_limits, audit_logs RESTART IDENTITY CASCADE"
        )
        yield connection


@pytest.fixture(scope="session")
def engine(database_url: str) -> Engine:
    return create_engine(database_url)


@pytest.fixture
def db(conn: psycopg.Connection, engine: Engine) -> Iterator[Session]:
    """A session on an empty database."""
    with Session(engine) as session:
        yield session
