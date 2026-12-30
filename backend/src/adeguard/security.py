"""Passwords, access tokens and refresh tokens.

Access tokens are short-lived JWTs sent in the Authorization header. Refresh tokens are random,
stored only as hashes, and work once. Reusing one means it was copied, so its family is revoked.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from adeguard.config import get_settings
from adeguard.db.models import RefreshToken, User

ACCESS_LIFETIME = timedelta(minutes=15)
REFRESH_LIFETIME = timedelta(days=14)
# Two tabs can refresh at the same moment with the same cookie. That is not theft.
REUSE_GRACE = timedelta(seconds=10)
ALGORITHM = "HS256"

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe())


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(user: User | None, password: str) -> bool:
    """Takes as long for an unknown user as for a wrong password, so timing reveals nothing."""
    try:
        _hasher.verify(user.password_hash if user else _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return user is not None


def create_access_token(user_id: uuid.UUID) -> str:
    claims = {"sub": str(user_id), "exp": datetime.now(UTC) + ACCESS_LIFETIME}
    return jwt.encode(claims, get_settings().jwt_secret.get_secret_value(), ALGORITHM)


def read_access_token(token: str) -> uuid.UUID | None:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_refresh_token(
    session: Session, user_id: uuid.UUID, family: uuid.UUID | None = None
) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            token_hash=_digest(token),
            family=family or uuid.uuid4(),
            user_id=user_id,
            expires_at=datetime.now(UTC) + REFRESH_LIFETIME,
        )
    )
    return token


def rotate_refresh_token(session: Session, token: str) -> tuple[uuid.UUID, str] | None:
    """Exchange a refresh token for a new one. The caller commits, also when this returns None."""
    now = datetime.now(UTC)
    row = session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _digest(token)).with_for_update()
    )
    if row is None or row.expires_at <= now:
        return None
    if row.used_at and now - row.used_at > REUSE_GRACE:
        session.execute(delete(RefreshToken).where(RefreshToken.family == row.family))
        return None
    row.used_at = row.used_at or now
    return row.user_id, issue_refresh_token(session, row.user_id, row.family)


def revoke_refresh_token(session: Session, token: str) -> None:
    family = select(RefreshToken.family).where(RefreshToken.token_hash == _digest(token))
    session.execute(delete(RefreshToken).where(RefreshToken.family.in_(family)))


def revoke_all(session: Session, user_id: uuid.UUID) -> None:
    session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))
