from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from adeguard.api.main import app
from adeguard.db.session import get_session


def client_for(url: str) -> TestClient:
    def session() -> Iterator[Session]:
        with Session(create_engine(url)) as db:
            yield db

    app.dependency_overrides[get_session] = session
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def test_ready_when_database_is_up(database_url: str) -> None:
    assert client_for(database_url).get("/health/ready").status_code == 200


def test_not_ready_but_alive_when_database_is_down() -> None:
    client = client_for("postgresql+psycopg://nobody@127.0.0.1:1/none?connect_timeout=2")
    assert client.get("/health/ready").status_code == 503
    assert client.get("/health/live").status_code == 200
