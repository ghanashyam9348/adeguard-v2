import threading
import uuid
from datetime import timedelta
from functools import lru_cache
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from adeguard.config import get_settings
from adeguard.db.models import AuditLog, User
from adeguard.db.session import get_session
from adeguard.ml.analyzer import Analyzer
from adeguard.ml.remote import download
from adeguard.security import read_access_token

Db = Annotated[Session, Depends(get_session)]


_loading = threading.Lock()


@lru_cache
def _load_analyzer() -> Analyzer:
    settings = get_settings()
    if settings.models_url:
        download(settings.models_url, settings.artifacts_dir)
    return Analyzer(settings.artifacts_dir, settings.model_threads)


def get_analyzer() -> Analyzer:
    with _loading:  # requests that arrive together must not each load the models
        return _load_analyzer()


Models = Annotated[Analyzer, Depends(get_analyzer)]


def current_user(
    session: Db,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
) -> User:
    user_id = read_access_token(credentials.credentials) if credentials else None
    # Read the user on every request, so disabling an account or a role takes effect at once.
    user = session.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(401, "Not signed in", {"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def admin_user(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrators only")
    return user


AdminUser = Annotated[User, Depends(admin_user)]


def client_ip(request: Request) -> str:
    """The address seen by the outermost trusted proxy. Anything further left can be forged."""
    hops = get_settings().trusted_proxies
    forwarded = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",")]
    if hops and len(forwarded) >= hops and forwarded[-hops]:
        return forwarded[-hops]
    return request.client.host if request.client else "unknown"


def limit(session: Session, key: str, allowed: int, window: timedelta, cost: int = 1) -> None:
    """Count this call and raise 429 if the key is over its limit. Refused calls cost nothing."""
    count, wait = session.execute(
        text(
            """
            INSERT INTO rate_limits AS r (key, window_start, count) VALUES (:key, now(), :cost)
            ON CONFLICT (key) DO UPDATE SET
                window_start = CASE WHEN r.window_start + :window <= now()
                    THEN now() ELSE r.window_start END,
                count = CASE WHEN r.window_start + :window <= now()
                    THEN :cost ELSE r.count + :cost END
            RETURNING count, extract(epoch FROM window_start + :window - now())::int AS wait
            """
        ),
        {"key": key[:400], "cost": cost, "window": window},
    ).one()
    if count > allowed:
        session.rollback()
        raise HTTPException(429, "Too many requests", {"Retry-After": str(max(wait, 1))})
    session.commit()


def audit(session: Session, user_id: uuid.UUID | None, action: str, **detail: Any) -> None:
    session.add(AuditLog(user_id=user_id, action=action, detail=detail))
