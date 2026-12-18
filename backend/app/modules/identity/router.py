import json
import sqlite3
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.security import (
    create_access_token,
    create_mfa_token,
    decode_token,
    encrypt_secret,
    hash_password,
    verify_password,
    verify_totp_or_dev_code,
)
from app.core.tenancy import AuthContext, RoleType, get_current_user, require_roles

router = APIRouter(tags=["identity"])


class LoginRequest(BaseModel):
    email_or_phone: str
    password: str
    tenant_subdomain: str | None = None


class MfaRequest(BaseModel):
    mfa_token: str
    code: str


class CreateUserRequest(BaseModel):
    name: str
    email: str
    phone: str = ""
    role: RoleType
    designation: str = ""
    password: str = Field(default="Sreerudra@2026", min_length=8)
    branch_ids: list[str] = Field(default_factory=list)


class UpdateUserRequest(BaseModel):
    on_duty: bool | None = None
    is_active: bool | None = None
    role: RoleType | None = None
    designation: str | None = None
    branch_ids: list[str] | None = None


def _user_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "tenant_id": row["tenant_id"],
        "name": row["name"],
        "email": row["email"],
        "phone": row["phone"],
        "role": row["role"],
        "designation": row["designation"],
        "mfa_enabled": bool(row["mfa_enabled"]),
        "on_duty": bool(row["on_duty"]),
        "is_active": bool(row["is_active"]),
        "branch_ids": json.loads(row["branch_ids_json"] or "[]"),
    }


def _issue_session(response: Response, user_row: sqlite3.Row) -> dict:
    token = create_access_token(
        {
            "tenant_id": user_row["tenant_id"],
            "user_id": user_row["id"],
            "role": user_row["role"],
        }
    )
    response.set_cookie(
        key="sr_access_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 8,
    )
    return {"mfa_required": False, "access_token": token, "user": _user_dict(user_row)}


@router.post("/auth/login")
def login(body: LoginRequest, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    identifier = body.email_or_phone.strip()
    if body.tenant_subdomain:
        row = conn.execute(
            """
            SELECT u.* FROM users u
            JOIN tenants t ON t.id = u.tenant_id
            WHERE t.subdomain = ? AND (lower(u.email) = lower(?) OR u.phone = ?)
            """,
            (body.tenant_subdomain.strip().lower(), identifier, identifier),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM users WHERE lower(email) = lower(?) OR phone = ?",
            (identifier, identifier),
        ).fetchone()

    if not row:
        raise ApiError(401, "INVALID_CREDENTIALS", "Invalid email/phone or password.")

    if not row["is_active"]:
        raise ApiError(403, "USER_INACTIVE", "This user account has been deactivated.")

    now = datetime.now(timezone.utc)
    if row["locked_until"]:
        locked_until = datetime.fromisoformat(row["locked_until"])
        if locked_until > now:
            raise ApiError(423, "ACCOUNT_LOCKED", "Too many failed attempts. Try again in 15 minutes.")

    if not verify_password(body.password, row["password_hash"]):
        attempts = int(row["failed_attempts"] or 0) + 1
        locked_until_val = (now + timedelta(minutes=15)).isoformat() if attempts >= 5 else None
        conn.execute(
            "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (attempts, locked_until_val, row["id"]),
        )
        conn.commit()
        if attempts >= 5:
            raise ApiError(423, "ACCOUNT_LOCKED", "Account locked for 15 minutes after 5 failed attempts.")
        raise ApiError(401, "INVALID_CREDENTIALS", "Invalid email/phone or password.")

    conn.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (row["id"],))

    mfa_required = bool(row["mfa_enabled"]) or row["role"] in {"management", "branch_manager", "platform_admin"}
    if mfa_required:
        mfa_token = create_mfa_token(row["tenant_id"], row["id"])
        return {
            "mfa_required": True,
            "mfa_token": mfa_token,
            "role": row["role"],
            "user_name": row["name"],
        }

    ip = request.client.host if request.client else None
    write_audit(
        conn,
        tenant_id=row["tenant_id"],
        user_id=row["id"],
        actor_name=row["name"],
        actor_role=row["role"],
        action="Signed In",
        entity="user",
        entity_id=row["id"],
        ip=ip,
    )
    return _issue_session(response, row)


@router.post("/auth/mfa")
def verify_mfa(body: MfaRequest, request: Request, response: Response, conn: sqlite3.Connection = Depends(get_db)):
    try:
        claims = decode_token(body.mfa_token)
    except jwt.PyJWTError as exc:
        raise ApiError(401, "INVALID_MFA_TOKEN", "MFA challenge expired or invalid.") from exc

    if claims.get("type") != "mfa_challenge":
        raise ApiError(401, "INVALID_MFA_TOKEN", "Invalid MFA challenge token.")

    row = conn.execute(
        "SELECT * FROM users WHERE id = ? AND tenant_id = ?",
        (claims.get("user_id"), claims.get("tenant_id")),
    ).fetchone()
    if not row or not row["is_active"]:
        raise ApiError(401, "USER_INACTIVE", "User account not available.")

    if not verify_totp_or_dev_code(row["mfa_secret_enc"] and "JBSWY3DPEHPK3PXP" or None, body.code):
        raise ApiError(401, "INVALID_MFA_CODE", "Invalid 6-digit verification code.")

    ip = request.client.host if request.client else None
    write_audit(
        conn,
        tenant_id=row["tenant_id"],
        user_id=row["id"],
        actor_name=row["name"],
        actor_role=row["role"],
        action="Signed In (MFA)",
        entity="user",
        entity_id=row["id"],
        ip=ip,
    )
    return _issue_session(response, row)


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie("sr_access_token")
    return {"ok": True}


@router.get("/me")
def get_me(ctx: AuthContext = Depends(get_current_user), conn: sqlite3.Connection = Depends(get_db)):
    tenant = conn.execute("SELECT id, name, subdomain, status FROM tenants WHERE id = ?", (ctx.tenant_id,)).fetchone()
    branches = conn.execute(
        "SELECT id, name, code, status, opens_on, hours_label, ai_paused FROM branches WHERE tenant_id = ? ORDER BY name",
        (ctx.tenant_id,),
    ).fetchall()
    return {
        "user": ctx.model_dump(),
        "tenant": dict(tenant) if tenant else None,
        "branches": [dict(b) | {"ai_paused": bool(b["ai_paused"])} for b in branches],
    }


@router.get("/users")
def list_users(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT * FROM users WHERE tenant_id = ? ORDER BY created_at DESC",
        (ctx.tenant_id,),
    ).fetchall()
    result = [_user_dict(r) for r in rows]
    if ctx.role == "branch_manager" and ctx.branch_ids:
        result = [
            u
            for u in result
            if not u["branch_ids"] or any(bid in ctx.branch_ids for bid in u["branch_ids"])
        ]
    return {"items": result}


@router.post("/users", status_code=201)
def create_user(
    body: CreateUserRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if ctx.role == "branch_manager" and body.role in {"management", "platform_admin"}:
        raise ApiError(403, "FORBIDDEN", "Branch managers cannot create management users.")

    dup = conn.execute(
        "SELECT 1 FROM users WHERE tenant_id = ? AND lower(email) = lower(?)",
        (ctx.tenant_id, body.email.strip()),
    ).fetchone()
    if dup:
        raise ApiError(409, "EMAIL_EXISTS", "A user with this email already exists.")

    user_id = f"usr-{uuid4().hex[:8]}"
    require_mfa = 1 if body.role in {"management", "branch_manager", "platform_admin"} else 0
    secret_enc = encrypt_secret("JBSWY3DPEHPK3PXP") if require_mfa else ""
    branch_ids = body.branch_ids or (ctx.branch_ids if ctx.role == "branch_manager" else [])

    conn.execute(
        """
        INSERT INTO users (id, tenant_id, name, email, phone, role, designation, password_hash, mfa_enabled, mfa_secret_enc, on_duty, is_active, branch_ids_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?)
        """,
        (
            user_id,
            ctx.tenant_id,
            body.name.strip(),
            body.email.strip(),
            body.phone.strip(),
            body.role,
            body.designation.strip() or body.role.replace("_", " ").title(),
            hash_password(body.password),
            require_mfa,
            secret_enc,
            json.dumps(branch_ids),
        ),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Invited User",
        entity="user",
        entity_id=user_id,
        data={"email": body.email, "role": body.role, "branch_ids": branch_ids},
        ip=request.client.host if request.client else None,
    )
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"user": _user_dict(row)}


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    body: UpdateUserRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    target = conn.execute(
        "SELECT * FROM users WHERE id = ? AND tenant_id = ?",
        (user_id, ctx.tenant_id),
    ).fetchone()
    if not target:
        raise ApiError(404, "USER_NOT_FOUND", "User not found.")

    if body.is_active is False:
        open_leads = conn.execute(
            "SELECT COUNT(*) AS c FROM leads WHERE tenant_id = ? AND owner_id = ? AND stage NOT IN ('lost', 'visited')",
            (ctx.tenant_id, user_id),
        ).fetchone()["c"]
        open_tasks = conn.execute(
            "SELECT COUNT(*) AS c FROM tasks WHERE tenant_id = ? AND owner_id = ? AND completed = 0",
            (ctx.tenant_id, user_id),
        ).fetchone()["c"]
        if open_leads > 0 or open_tasks > 0:
            raise ApiError(
                409,
                "OPEN_WORK_ASSIGNED",
                "Cannot deactivate user while they still own open leads or incomplete tasks. Reassign first.",
                details={"open_leads": open_leads, "open_tasks": open_tasks},
            )

    new_role = body.role or target["role"]
    new_mfa = 1 if new_role in {"management", "branch_manager", "platform_admin"} else target["mfa_enabled"]
    conn.execute(
        """
        UPDATE users
        SET on_duty = ?, is_active = ?, role = ?, mfa_enabled = ?, designation = ?, branch_ids_json = ?
        WHERE id = ? AND tenant_id = ?
        """,
        (
            int(body.on_duty) if body.on_duty is not None else target["on_duty"],
            int(body.is_active) if body.is_active is not None else target["is_active"],
            new_role,
            new_mfa,
            body.designation if body.designation is not None else target["designation"],
            json.dumps(body.branch_ids) if body.branch_ids is not None else target["branch_ids_json"],
            user_id,
            ctx.tenant_id,
        ),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Updated User",
        entity="user",
        entity_id=user_id,
        data=body.model_dump(exclude_none=True),
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"user": _user_dict(updated)}


class ForgotPasswordRequest(BaseModel):
    email_or_phone: str


class ResetPasswordRequest(BaseModel):
    email_or_phone: str
    code: str
    new_password: str = Field(min_length=8)


@router.post("/auth/forgot-password")
def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
):
    from app.core.config import settings
    from app.core.security import hash_api_key

    identifier = body.email_or_phone.strip()
    user = conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?) OR phone = ? LIMIT 1",
        (identifier, identifier),
    ).fetchone()
    if not user:
        return {"sent": True, "expires_in_sec": 600}

    otp_code = "123456" if settings.app_env != "production" else f"{uuid4().int % 900000 + 100000}"
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    conn.execute(
        "INSERT INTO password_resets (id, tenant_id, user_id, code_hash, expires_at) VALUES (?, ?, ?, ?, ?)",
        (f"pr-{uuid4().hex[:8]}", user["tenant_id"], user["id"], hash_api_key(otp_code), expires_at),
    )
    write_audit(
        conn,
        tenant_id=user["tenant_id"],
        user_id=user["id"],
        actor_name=user["name"],
        actor_role=user["role"],
        action="Requested Password Reset Code",
        entity="user",
        entity_id=user["id"],
        ip=request.client.host if request.client else None,
    )
    res: dict = {"sent": True, "expires_in_sec": 600}
    if settings.app_env != "production":
        res["dev_code"] = otp_code
    return res


@router.post("/auth/reset-password")
def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
):
    from app.core.security import hash_api_key

    identifier = body.email_or_phone.strip()
    user = conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?) OR phone = ? LIMIT 1",
        (identifier, identifier),
    ).fetchone()
    if not user:
        raise ApiError(404, "USER_NOT_FOUND", "No matching account found.")

    reset_row = conn.execute(
        """
        SELECT * FROM password_resets
        WHERE user_id = ? AND used = 0
        ORDER BY created_at DESC LIMIT 1
        """,
        (user["id"],),
    ).fetchone()
    now_iso = datetime.now(timezone.utc).isoformat()
    if not reset_row or reset_row["expires_at"] < now_iso or reset_row["code_hash"] != hash_api_key(body.code.strip()):
        raise ApiError(401, "INVALID_RESET_CODE", "Reset code is invalid or expired.")

    conn.execute("UPDATE users SET password_hash = ?, failed_attempts = 0, locked_until = NULL WHERE id = ?", (hash_password(body.new_password), user["id"]))
    conn.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (reset_row["id"],))
    write_audit(
        conn,
        tenant_id=user["tenant_id"],
        user_id=user["id"],
        actor_name=user["name"],
        actor_role=user["role"],
        action="Completed Password Reset",
        entity="user",
        entity_id=user["id"],
        ip=request.client.host if request.client else None,
    )
    return {"ok": True}
