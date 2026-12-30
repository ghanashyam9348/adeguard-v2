from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from adeguard import security
from adeguard.api.deps import CurrentUser, Db, audit, client_ip, limit
from adeguard.api.schemas import UserOut
from adeguard.db.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "adeguard_refresh"
COOKIE_PATH = "/api/auth"

Email = Annotated[EmailStr, Field(max_length=320), AfterValidator(str.lower)]


class Login(BaseModel):
    email: Email
    password: str = Field(max_length=200)


class Registration(BaseModel):
    email: Email
    password: str = Field(min_length=12, max_length=200)


class Token(BaseModel):
    access_token: str
    expires_in: int = int(security.ACCESS_LIFETIME.total_seconds())


def set_cookie(response: Response, token: str) -> None:
    # HttpOnly keeps it from scripts. SameSite=Strict keeps other sites from sending it.
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(security.REFRESH_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        secure=True,
        httponly=True,
        samesite="strict",
    )


@router.post("/register", status_code=201)
def register(body: Registration, request: Request, session: Db) -> UserOut:
    limit(session, f"register:{client_ip(request)}", 10, timedelta(hours=1))
    user = User(email=body.email, password_hash=security.hash_password(body.password))
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "This email is already registered") from exc
    audit(session, user.id, "register")
    session.commit()
    return UserOut.model_validate(user)


@router.post("/login")
def login(body: Login, request: Request, response: Response, session: Db) -> Token:
    ip = client_ip(request)
    # The account limit includes the address, so an attacker cannot lock the owner out.
    limit(session, f"login-ip:{ip}", 30, timedelta(minutes=15))
    limit(session, f"login:{body.email}:{ip}", 10, timedelta(minutes=15))
    user = session.scalar(select(User).where(User.email == body.email))
    if not security.verify_password(user, body.password) or user is None or not user.is_active:
        audit(session, user.id if user else None, "login_failed", ip=ip)
        session.commit()
        raise HTTPException(401, "Wrong email or password")
    set_cookie(response, security.issue_refresh_token(session, user.id))
    audit(session, user.id, "login", ip=ip)
    session.commit()
    return Token(access_token=security.create_access_token(user.id))


@router.post("/refresh")
def refresh(
    response: Response,
    session: Db,
    adeguard_refresh: Annotated[str | None, Cookie()] = None,
) -> Token:
    rotated = security.rotate_refresh_token(session, adeguard_refresh or "")
    session.commit()
    if rotated is None:
        raise HTTPException(401, "Session expired")
    user_id, token = rotated
    set_cookie(response, token)
    return Token(access_token=security.create_access_token(user_id))


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    session: Db,
    adeguard_refresh: Annotated[str | None, Cookie()] = None,
) -> None:
    security.revoke_refresh_token(session, adeguard_refresh or "")
    session.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH, secure=True, httponly=True, samesite="strict")


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
