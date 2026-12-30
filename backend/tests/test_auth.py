from datetime import UTC, datetime, timedelta

import jwt
import pytest
from api_support import PASSWORD, make_client, sign_in
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from adeguard.db.models import AuditLog, RefreshToken, User

COOKIE = "adeguard_refresh"


@pytest.fixture
def client(db: Session, engine: Engine) -> TestClient:
    return make_client(engine)


def login(client: TestClient, email: str = "a@example.com", password: str = PASSWORD) -> int:
    body = {"email": email, "password": password}
    return client.post("/api/auth/login", json=body).status_code


def test_register_login_me(client: TestClient) -> None:
    sign_in(client, "Mixed@Example.com")
    me = client.get("/api/auth/me").json()
    assert (me["email"], me["role"]) == ("mixed@example.com", "analyst")
    assert "password_hash" not in me


def test_registration_cannot_choose_a_role(client: TestClient) -> None:
    body = {"email": "x@example.com", "password": PASSWORD, "role": "admin"}
    assert client.post("/api/auth/register", json=body).json()["role"] == "analyst"


def test_weak_password_and_duplicate_email_are_refused(client: TestClient) -> None:
    body = {"email": "a@example.com", "password": "short"}
    assert client.post("/api/auth/register", json=body).status_code == 422
    body["password"] = PASSWORD
    assert client.post("/api/auth/register", json=body).status_code == 201
    body["email"] = "A@EXAMPLE.COM"
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_wrong_password_and_unknown_user_look_the_same(client: TestClient) -> None:
    sign_in(client)
    answers = [
        client.post("/api/auth/login", json={"email": e, "password": "wrong"})
        for e in ("a@example.com", "nobody@example.com")
    ]
    assert answers[0].status_code == answers[1].status_code == 401
    assert answers[0].json() == answers[1].json()


@pytest.mark.parametrize("kind", ["garbage", "unsigned", "other_key", "expired"])
def test_forged_and_expired_tokens_are_refused(client: TestClient, kind: str) -> None:
    sign_in(client)
    user_id = client.get("/api/auth/me").json()["id"]
    later = datetime.now(UTC) + timedelta(hours=1)
    token = {
        "garbage": "mock_jwt_token",
        "unsigned": jwt.encode({"sub": user_id, "exp": later}, None, "none"),
        "other_key": jwt.encode({"sub": user_id, "exp": later}, "k" * 32, "HS256"),
        "expired": jwt.encode(
            {"sub": user_id, "exp": datetime.now(UTC) - timedelta(seconds=1)},
            "test-secret-test-secret-test-secret",
            "HS256",
        ),
    }[kind]
    client.headers["Authorization"] = f"Bearer {token}"
    assert client.get("/api/auth/me").status_code == 401


def test_refresh_rotates_and_logout_ends_the_session(client: TestClient) -> None:
    sign_in(client)
    first = client.cookies[COOKIE]
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.cookies[COOKIE] != first
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401


def test_replaying_a_stolen_refresh_token_revokes_the_family(
    client: TestClient, db: Session
) -> None:
    sign_in(client)
    stolen = client.cookies[COOKIE]
    client.post("/api/auth/refresh")
    current = client.cookies[COOKIE]
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.used_at.is_not(None))
        .values(used_at=datetime.now(UTC) - timedelta(minutes=1))
    )
    db.commit()
    for token in (stolen, current):
        client.cookies.clear()
        response = client.post("/api/auth/refresh", headers={"Cookie": f"{COOKIE}={token}"})
        assert response.status_code == 401


def test_cookie_is_protected_and_not_stored_in_clear(client: TestClient, db: Session) -> None:
    body = {"email": "a@example.com", "password": PASSWORD}
    client.post("/api/auth/register", json=body)
    header = client.post("/api/auth/login", json=body).headers["set-cookie"].lower()
    assert all(flag in header for flag in ("httponly", "secure", "samesite=strict"))
    assert db.get(RefreshToken, client.cookies[COOKIE]) is None


def test_login_attempts_are_limited_per_address(engine: Engine, client: TestClient) -> None:
    sign_in(client)
    codes = [login(client, password="wrong") for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429
    # Adding a fake address on the left of the header does not reset the count.
    forged = {"X-Forwarded-For": "1.2.3.4, 10.0.0.1"}
    body = {"email": "a@example.com", "password": PASSWORD}
    assert client.post("/api/auth/login", json=body, headers=forged).status_code == 429
    # The owner, elsewhere, is not locked out.
    assert login(make_client(engine, ip="10.9.9.9")) == 200


def test_admin_controls_accounts(engine: Engine, client: TestClient, db: Session) -> None:
    user, admin = sign_in(client), sign_in(make_client(engine), "boss@example.com")
    assert admin.get("/api/admin/users").status_code == 403
    db.execute(update(User).where(User.email == "boss@example.com").values(role="admin"))
    db.commit()

    accounts = {u["email"]: u["id"] for u in admin.get("/api/admin/users").json()}
    target = f"/api/admin/users/{accounts['a@example.com']}"
    assert admin.patch(target, json={"is_active": False}).status_code == 200
    # The access token has not expired, but the account is off.
    assert user.get("/api/auth/me").status_code == 401
    assert user.post("/api/auth/refresh").status_code == 401
    own = f"/api/admin/users/{accounts['boss@example.com']}"
    assert admin.patch(own, json={"role": "analyst"}).status_code == 409

    assert admin.get("/api/admin/audit").json()[0]["action"] == "change_user"
    assert db.scalar(select(func.count()).where(AuditLog.action == "login")) == 2
