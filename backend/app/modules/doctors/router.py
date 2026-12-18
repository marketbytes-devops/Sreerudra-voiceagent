import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, get_current_user, require_roles

router = APIRouter(tags=["doctors"])


class CreateLeaveRequest(BaseModel):
    doctor_id: str
    date: str
    reason: str = ""


class ScheduleBlock(BaseModel):
    day_of_week: int
    start_time: str
    end_time: str
    slot_minutes: int = 30
    branch_id: str | None = None


class UpdateDoctorSchedulesRequest(BaseModel):
    blocks: list[ScheduleBlock]


@router.get("/doctors")
def list_doctors(
    branch_id: str | None = None,
    ctx: AuthContext = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    if branch_id and branch_id != "all":
        rows = conn.execute(
            "SELECT * FROM doctors WHERE tenant_id = ? AND branch_id = ? ORDER BY name",
            (ctx.tenant_id, branch_id),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM doctors WHERE tenant_id = ? ORDER BY name", (ctx.tenant_id,)).fetchall()

    items = []
    for r in rows:
        scheds = conn.execute(
            "SELECT id, branch_id, day_of_week, start_time, end_time, slot_minutes, is_active FROM doctor_schedules WHERE doctor_id = ? AND tenant_id = ? ORDER BY day_of_week ASC, start_time ASC",
            (r["id"], ctx.tenant_id),
        ).fetchall()
        items.append(dict(r) | {"schedules": [dict(s) for s in scheds]})
    return {"items": items}


@router.put("/doctors/{doctor_id}/schedules")
def update_doctor_schedules(
    doctor_id: str,
    body: UpdateDoctorSchedulesRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    doc = conn.execute("SELECT * FROM doctors WHERE id = ? AND tenant_id = ?", (doctor_id, ctx.tenant_id)).fetchone()
    if not doc:
        raise ApiError(404, "DOCTOR_NOT_FOUND", "Doctor not found.")
    conn.execute("DELETE FROM doctor_schedules WHERE doctor_id = ? AND tenant_id = ?", (doctor_id, ctx.tenant_id))
    for block in body.blocks:
        conn.execute(
            "INSERT INTO doctor_schedules (id, tenant_id, doctor_id, branch_id, day_of_week, start_time, end_time, slot_minutes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (f"sch-{uuid4().hex[:8]}", ctx.tenant_id, doctor_id, block.branch_id or doc["branch_id"], block.day_of_week, block.start_time, block.end_time, block.slot_minutes),
        )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Updated Doctor Schedule", entity="doctor", entity_id=doctor_id, data={"blocks": len(body.blocks)}, ip=request.client.host if request.client else None)
    return {"ok": True}


@router.get("/doctors/leaves")
def list_leaves(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM doctor_leaves WHERE tenant_id = ? ORDER BY date ASC", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/doctors/leaves", status_code=201)
def create_leave(
    body: CreateLeaveRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    doc = conn.execute("SELECT * FROM doctors WHERE id = ? AND tenant_id = ?", (body.doctor_id, ctx.tenant_id)).fetchone()
    if not doc:
        raise ApiError(404, "DOCTOR_NOT_FOUND", "Doctor not found.")
    leave_id = f"lv-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO doctor_leaves (id, tenant_id, doctor_id, date, reason) VALUES (?, ?, ?, ?, ?)",
        (leave_id, ctx.tenant_id, body.doctor_id, body.date, body.reason.strip()),
    )
    row = conn.execute("SELECT * FROM doctor_leaves WHERE id = ?", (leave_id,)).fetchone()
    return {"leave": dict(row)}


@router.post("/doctors/leaves/{leave_id}/approve")
def approve_leave(
    leave_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    leave = conn.execute("SELECT * FROM doctor_leaves WHERE id = ? AND tenant_id = ?", (leave_id, ctx.tenant_id)).fetchone()
    if not leave:
        raise ApiError(404, "LEAVE_NOT_FOUND", "Leave request not found.")
    conn.execute("UPDATE doctor_leaves SET status = 'approved' WHERE id = ?", (leave_id,))
    affected = conn.execute(
        """
        SELECT id, patient_name, date, time_label, mode, status
        FROM appointments
        WHERE tenant_id = ? AND doctor_id = ? AND date = ? AND status IN ('held', 'confirmed')
        """,
        (ctx.tenant_id, leave["doctor_id"], leave["date"]),
    ).fetchall()
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Approved Doctor Leave",
        entity="doctor_leave",
        entity_id=leave_id,
        data={"affected_bookings": len(affected)},
        ip=request.client.host if request.client else None,
    )
    return {"status": "approved", "affected_appointments": [dict(a) for a in affected]}
