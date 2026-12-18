import json
import sqlite3
from typing import Callable, Literal

import jwt
from fastapi import Depends, Request
from pydantic import BaseModel

from app.core.database import get_db
from app.core.errors import ApiError
from app.core.security import decode_token

RoleType = Literal["management", "branch_manager", "front_office", "doctor", "marketing", "platform_admin"]


class AuthContext(BaseModel):
    tenant_id: str
    user_id: str
    user_name: str
    role: RoleType
    designation: str
    branch_ids: list[str]


def _extract_bearer_or_cookie(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.removeprefix("Bearer ").strip()
    cookie_token = request.cookies.get("sr_access_token")
    if cookie_token:
        return cookie_token
    raise ApiError(401, "UNAUTHENTICATED", "Sign in required.")


def get_current_user(request: Request, conn: sqlite3.Connection = Depends(get_db)) -> AuthContext:
    token = _extract_bearer_or_cookie(request)
    try:
        claims = decode_token(token)
    except jwt.PyJWTError as exc:
        raise ApiError(401, "INVALID_TOKEN", "Session expired or invalid.") from exc

    if claims.get("type") != "access":
        raise ApiError(401, "INVALID_TOKEN", "Invalid token type.")

    row = conn.execute(
        "SELECT id, tenant_id, name, role, designation, branch_ids_json, is_active FROM users WHERE id = ? AND tenant_id = ?",
        (claims.get("user_id"), claims.get("tenant_id")),
    ).fetchone()
    if not row or not row["is_active"]:
        raise ApiError(401, "USER_INACTIVE", "User account is inactive or not found.")

    if hasattr(conn, "set_tenant_context"):
        # Platform admins manage multiple tenants; hospital staff are locked to their own tenant via PostgreSQL RLS
        conn.set_tenant_context(None if row["role"] == "platform_admin" else row["tenant_id"])

    return AuthContext(
        tenant_id=row["tenant_id"],
        user_id=row["id"],
        user_name=row["name"],
        role=row["role"],
        designation=row["designation"],
        branch_ids=json.loads(row["branch_ids_json"] or "[]"),
    )


def require_roles(*allowed_roles: RoleType) -> Callable[[AuthContext], AuthContext]:
    def dependency(ctx: AuthContext = Depends(get_current_user)) -> AuthContext:
        if ctx.role not in allowed_roles:
            raise ApiError(403, "FORBIDDEN", f"Role '{ctx.role}' cannot access this endpoint.")
        return ctx

    return dependency


def enforce_branch_scope(ctx: AuthContext, branch_id: str) -> None:
    if ctx.role in {"management", "marketing", "platform_admin"}:
        return
    if ctx.branch_ids and branch_id not in ctx.branch_ids:
        raise ApiError(403, "BRANCH_FORBIDDEN", "You cannot access records outside your assigned branch.")
