import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from adeguard.api.deps import AdminUser, Db, audit
from adeguard.api.schemas import AuditOut, UserOut
from adeguard.db.models import AuditLog, User
from adeguard.security import revoke_all

router = APIRouter(prefix="/admin", tags=["admin"])


class UserChange(BaseModel):
    role: Literal["analyst", "admin"] | None = None
    is_active: bool | None = None


@router.get("/users")
def users(session: Db, _: AdminUser) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in session.scalars(select(User).order_by(User.email))]


@router.patch("/users/{user_id}")
def change_user(user_id: uuid.UUID, body: UserChange, session: Db, admin: AdminUser) -> UserOut:
    if user_id == admin.id:
        raise HTTPException(409, "You cannot change your own account")
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    changes = body.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(user, field, value)
    if body.is_active is False:
        revoke_all(session, user.id)
    audit(session, admin.id, "change_user", target=str(user.id), **changes)
    session.commit()
    return UserOut.model_validate(user)


@router.get("/audit")
def audit_log(
    session: Db, _: AdminUser, limit: Annotated[int, Query(ge=1, le=200)] = 100
) -> list[AuditOut]:
    rows = session.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    return [
        AuditOut(id=a.id, created_at=a.created_at, email=email, action=a.action, detail=a.detail)
        for a, email in rows
    ]
