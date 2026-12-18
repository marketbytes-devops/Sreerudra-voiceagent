import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles

router = APIRouter(tags=["care"])


class CreateAdmissionRequest(BaseModel):
    branch_id: str
    lead_id: str | None = None
    patient_name: str
    treatment: str
    estimate_inr: int = 0


class AdvanceAdmissionRequest(BaseModel):
    stage: Literal["enquiry", "doctor_review", "estimate_shared", "date_fixed", "admitted", "dropped"]
    drop_reason: str | None = None


class CreateFeedbackRequest(BaseModel):
    branch_id: str
    lead_id: str | None = None
    patient_name: str
    rating: int
    comment: str = ""


class ResolveFeedbackRequest(BaseModel):
    complaint_step: Literal["acknowledged", "patient_contacted", "resolved"]


@router.get("/admissions")
def list_admissions(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM admissions WHERE tenant_id = ? ORDER BY created_at DESC", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/admissions", status_code=201)
def create_admission(
    body: CreateAdmissionRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    adm_id = f"adm-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO admissions (id, tenant_id, branch_id, lead_id, patient_name, treatment, estimate_inr) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (adm_id, ctx.tenant_id, body.branch_id, body.lead_id, body.patient_name.strip(), body.treatment.strip(), body.estimate_inr),
    )
    row = conn.execute("SELECT * FROM admissions WHERE id = ?", (adm_id,)).fetchone()
    return {"admission": dict(row)}


@router.post("/admissions/{adm_id}/advance")
def advance_admission(
    adm_id: str,
    body: AdvanceAdmissionRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM admissions WHERE id = ? AND tenant_id = ?", (adm_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "ADMISSION_NOT_FOUND", "Admission enquiry not found.")
    if body.stage == "dropped" and not (body.drop_reason or "").strip():
        raise ApiError(422, "DROP_REASON_REQUIRED", "Dropping an admission enquiry requires a reason.")
    conn.execute("UPDATE admissions SET stage = ?, drop_reason = ? WHERE id = ?", (body.stage, body.drop_reason, adm_id))
    updated = conn.execute("SELECT * FROM admissions WHERE id = ?", (adm_id,)).fetchone()
    return {"admission": dict(updated)}


class CreateFollowUpRequest(BaseModel):
    branch_id: str
    lead_id: str | None = None
    patient_name: str
    treatment: str
    day_label: str = "Doctor review"
    due_at: str


@router.get("/follow-ups")
def list_follow_ups(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM treatment_follow_ups WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/follow-ups", status_code=201)
def create_follow_up(
    body: CreateFollowUpRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    fu_id = f"fu-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO treatment_follow_ups (id, tenant_id, branch_id, lead_id, patient_name, treatment, day_label, status, due_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'scheduled', ?)",
        (fu_id, ctx.tenant_id, body.branch_id, body.lead_id, body.patient_name.strip(), body.treatment.strip(), body.day_label, body.due_at),
    )
    row = conn.execute("SELECT * FROM treatment_follow_ups WHERE id = ?", (fu_id,)).fetchone()
    return {"follow_up": dict(row)}


@router.get("/feedback")
def list_feedback(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM feedback WHERE tenant_id = ? ORDER BY created_at DESC", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) | {"promos_paused": bool(r["promos_paused"])} for r in rows]}


@router.post("/feedback", status_code=201)
def create_feedback(
    body: CreateFeedbackRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    fb_id = f"fb-{uuid4().hex[:8]}"
    is_low = body.rating <= 2
    step = "open" if is_low else "resolved"
    conn.execute(
        "INSERT INTO feedback (id, tenant_id, branch_id, lead_id, patient_name, rating, comment, complaint_step, promos_paused) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (fb_id, ctx.tenant_id, body.branch_id, body.lead_id, body.patient_name.strip(), body.rating, body.comment.strip(), step, int(is_low)),
    )
    if is_low and body.lead_id:
        conn.execute(
            "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, ?, ?, 'Within 4 hours')",
            (f"tsk-cmp-{uuid4().hex[:6]}", ctx.tenant_id, body.lead_id, body.branch_id, ctx.user_id, f"Resolve low-rating complaint ({body.rating}/5) for {body.patient_name}"),
        )
    row = conn.execute("SELECT * FROM feedback WHERE id = ?", (fb_id,)).fetchone()
    return {"feedback": dict(row) | {"promos_paused": bool(row["promos_paused"])}}


@router.post("/feedback/{fb_id}/resolve")
def resolve_feedback(
    fb_id: str,
    body: ResolveFeedbackRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM feedback WHERE id = ? AND tenant_id = ?", (fb_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "FEEDBACK_NOT_FOUND", "Feedback record not found.")
    promos_paused = 0 if body.complaint_step == "resolved" else 1
    conn.execute("UPDATE feedback SET complaint_step = ?, promos_paused = ? WHERE id = ?", (body.complaint_step, promos_paused, fb_id))
    updated = conn.execute("SELECT * FROM feedback WHERE id = ?", (fb_id,)).fetchone()
    return {"feedback": dict(updated) | {"promos_paused": bool(updated["promos_paused"])}}
