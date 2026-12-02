from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Tenant, User
from app.db.session import get_db


@dataclass(frozen=True)
class Actor:
    user_id: str
    tenant_id: str
    role: str


def get_actor(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    authorization: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
) -> Actor:
    settings = get_settings()
    if settings.auth_mode == "jwt":
        if not authorization or not authorization.startswith("Bearer ") or not settings.jwt_secret:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer authentication is required")
        try:
            payload = jwt.decode(authorization[7:], settings.jwt_secret.get_secret_value(), algorithms=[settings.jwt_algorithm])
            tenant_id, user_id, role = payload["tenant_id"], payload["sub"], payload.get("role", "reviewer")
        except (jwt.PyJWTError, KeyError) as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token") from exc
    else:
        tenant_id, user_id, role = x_tenant_id or "local-tenant", x_user_id or "local-user", "admin"
    if not all(isinstance(item, str) and 1 <= len(item) <= 64 for item in (tenant_id, user_id)):
        raise HTTPException(status_code=400, detail="Invalid tenant or user identity")
    tenant = db.get(Tenant, tenant_id)
    user = db.get(User, user_id)
    if settings.auth_mode == "local":
        if not tenant:
            tenant = Tenant(id=tenant_id, name=f"Tenant {tenant_id}")
            db.add(tenant)
        if not user:
            user = User(id=user_id, tenant_id=tenant_id, email=f"{user_id}@local.invalid", role=role)
            db.add(user)
            db.commit()
    elif not tenant or not user:
        raise HTTPException(status_code=403, detail="Authenticated user is not provisioned for this tenant")
    elif user.tenant_id != tenant_id or not user.active:
        raise HTTPException(status_code=403, detail="User is not a member of this tenant")
    return Actor(user_id=user_id, tenant_id=tenant_id, role=user.role if settings.auth_mode == "jwt" else role)


def require_reviewer(actor: Annotated[Actor, Depends(get_actor)]) -> Actor:
    if actor.role not in {"admin", "reviewer"}:
        raise HTTPException(status_code=403, detail="Reviewer role required")
    return actor


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")
