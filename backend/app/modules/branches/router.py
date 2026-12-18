import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, enforce_branch_scope, get_current_user, require_roles

router = APIRouter(tags=["branches"])


class CreateBranchRequest(BaseModel):
    name: str
    code: str
    status: Literal["open", "opening_soon", "closed"] = "open"
    opens_on: str | None = None
    hours_label: str = "08:00 - 20:00 IST"
    phone: str = ""
    front_desk_phone: str = ""


class UpdateBranchRequest(BaseModel):
    name: str | None = None
    status: Literal["open", "opening_soon", "closed"] | None = None
    opens_on: str | None = None
    hours_label: str | None = None
    phone: str | None = None
    front_desk_phone: str | None = None
    ai_paused: bool | None = None


def _branch_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "tenant_id": row["tenant_id"],
        "name": row["name"],
        "code": row["code"],
        "status": row["status"],
        "opens_on": row["opens_on"],
        "hours_label": row["hours_label"],
        "phone": row["phone"],
        "front_desk_phone": row["front_desk_phone"],
        "ai_paused": bool(row["ai_paused"]),
        "timezone": row["timezone"],
    }


@router.get("/branches")
def list_branches(
    ctx: AuthContext = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT * FROM branches WHERE tenant_id = ? ORDER BY name",
        (ctx.tenant_id,),
    ).fetchall()
    return {"items": [_branch_dict(r) for r in rows]}


@router.post("/branches", status_code=201)
def create_branch(
    body: CreateBranchRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    dup = conn.execute(
        "SELECT 1 FROM branches WHERE tenant_id = ? AND upper(code) = upper(?)",
        (ctx.tenant_id, body.code.strip()),
    ).fetchone()
    if dup:
        raise ApiError(409, "BRANCH_CODE_EXISTS", "Branch code already exists in this hospital.")

    branch_id = f"br-{uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO branches (id, tenant_id, name, code, status, opens_on, hours_label, phone, front_desk_phone)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            branch_id,
            ctx.tenant_id,
            body.name.strip(),
            body.code.strip().upper(),
            body.status,
            body.opens_on,
            body.hours_label.strip(),
            body.phone.strip(),
            body.front_desk_phone.strip(),
        ),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Created Branch",
        entity="branch",
        entity_id=branch_id,
        data={"name": body.name, "code": body.code.upper(), "status": body.status},
        ip=request.client.host if request.client else None,
    )
    row = conn.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
    return {"branch": _branch_dict(row)}


@router.patch("/branches/{branch_id}")
def update_branch(
    branch_id: str,
    body: UpdateBranchRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    enforce_branch_scope(ctx, branch_id)
    row = conn.execute(
        "SELECT * FROM branches WHERE id = ? AND tenant_id = ?",
        (branch_id, ctx.tenant_id),
    ).fetchone()
    if not row:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")

    conn.execute(
        """
        UPDATE branches
        SET name = ?, status = ?, opens_on = ?, hours_label = ?, phone = ?, front_desk_phone = ?, ai_paused = ?
        WHERE id = ? AND tenant_id = ?
        """,
        (
            body.name.strip() if body.name is not None else row["name"],
            body.status if body.status is not None else row["status"],
            body.opens_on if body.opens_on is not None else row["opens_on"],
            body.hours_label.strip() if body.hours_label is not None else row["hours_label"],
            body.phone.strip() if body.phone is not None else row["phone"],
            body.front_desk_phone.strip() if body.front_desk_phone is not None else row["front_desk_phone"],
            int(body.ai_paused) if body.ai_paused is not None else row["ai_paused"],
            branch_id,
            ctx.tenant_id,
        ),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Updated Branch",
        entity="branch",
        entity_id=branch_id,
        data=body.model_dump(exclude_none=True),
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM branches WHERE id = ?", (branch_id,)).fetchone()
    return {"branch": _branch_dict(updated)}
