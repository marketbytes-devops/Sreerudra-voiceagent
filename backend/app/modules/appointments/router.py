from datetime import datetime, timedelta, timezone
import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, get_current_user, require_roles
from app.modules.appointments.slot_service import (
    IST,
    compute_slots_for_date,
    generate_ayur_code,
    has_collision,
    parse_date_time_ist,
    resolve_doctor_strict,
)

router = APIRouter(tags=["appointments"])


class HoldSlotRequest(BaseModel):
    branch_id: str
    doctor_id: str | None = None
    doctor_name: str | None = None
    lead_id: str | None = None
    patient_name: str
    patient_age: str | None = None
    date: str
    time_label: str
    mode: Literal["in_person", "online"] = "in_person"
    notes: str = ""


class ConfirmSlotRequest(BaseModel):
    appointment_id: str


class RescheduleRequest(BaseModel):
    date: str
    time_label: str
    doctor_id: str | None = None
    doctor_name: str | None = None


@router.get("/appointments")
def list_appointments(
    branch_id: str | None = None,
    date: str | None = None,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = """
        SELECT a.*, d.name AS doctor_name, b.name AS branch_name
        FROM appointments a
        JOIN doctors d ON d.id = a.doctor_id
        JOIN branches b ON b.id = a.branch_id
        WHERE a.tenant_id = ?
    """
    params: list[str] = [ctx.tenant_id]
    if branch_id and branch_id != "all":
        sql += " AND a.branch_id = ?"
        params.append(branch_id)
    if date:
        norm_date, _ = parse_date_time_ist(date)
        sql += " AND a.date = ?"
        params.append(norm_date)
    sql += " ORDER BY a.date ASC, a.time_label ASC"
    rows = conn.execute(sql, params).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/availability")
def get_availability(
    branch_id: str,
    doctor_id: str,
    date: str,
    ctx: AuthContext = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    doc = resolve_doctor_strict(conn, ctx.tenant_id, doctor_id=doctor_id)
    target_date, _ = parse_date_time_ist(date)
    res = compute_slots_for_date(
        conn,
        tenant_id=ctx.tenant_id,
        doctor_id=doc["id"],
        branch_id=branch_id,
        date_str=target_date,
    )
    return res | {"doctor_id": doc["id"], "doctor_name": doc["name"], "fee_inr": doc["fee_inr"]}


@router.post("/appointments/hold", status_code=201)
def hold_slot(
    body: HoldSlotRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    branch = conn.execute("SELECT * FROM branches WHERE id = ? AND tenant_id = ?", (body.branch_id, ctx.tenant_id)).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")
    if branch["status"] != "open":
        raise ApiError(
            409,
            "BRANCH_NOT_OPEN",
            f"Bookings for {branch['name']} open on {branch['opens_on'] or 'a later date'}. Capture enquiry only.",
        )

    doc = resolve_doctor_strict(conn, ctx.tenant_id, doctor_id=body.doctor_id, doctor_name=body.doctor_name)
    target_date, parsed_time = parse_date_time_ist(body.date)
    slot_time = body.time_label.strip() or parsed_time or "10:00"

    avail = compute_slots_for_date(
        conn,
        tenant_id=ctx.tenant_id,
        doctor_id=doc["id"],
        branch_id=body.branch_id,
        date_str=target_date,
    )
    if avail["on_leave"]:
        raise ApiError(409, "DOCTOR_ON_LEAVE", f"{doc['name']} is on approved leave on {target_date}.")
    if not avail["slots"]:
        raise ApiError(409, "NO_OP_SCHEDULE", f"{doc['name']} does not have OP hours on {target_date}.")

    matching = next((s for s in avail["slots"] if s["time_label"] == slot_time), None)
    if matching and matching["status"] == "past":
        raise ApiError(422, "PAST_SLOT", "Cannot book a slot in the past (IST).")

    if has_collision(conn, ctx.tenant_id, doc["id"], target_date, slot_time) or (matching and matching["status"] != "free"):
        raise ApiError(
            409,
            "SLOT_TAKEN",
            "That slot is already held, booked, or outside doctor OP schedule.",
            details={"alternative_slots": avail["free_slots"][:4]},
        )

    held_until = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    appt_id = f"apt-{uuid4().hex[:8]}"
    code = generate_ayur_code(conn, ctx.tenant_id)
    note_text = f"Confirmation: {code}" + (f" | Age: {body.patient_age} yrs" if body.patient_age else "") + (f" | {body.notes}" if body.notes else "")
    try:
        conn.execute(
            """
            INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, patient_age, date, time_label, mode, status, confirmation_code, held_until, fee_amount, fee_currency, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'held', ?, ?, ?, 'INR', ?)
            """,
            (
                appt_id,
                ctx.tenant_id,
                body.branch_id,
                doc["id"],
                body.lead_id,
                body.patient_name.strip(),
                body.patient_age,
                target_date,
                slot_time,
                body.mode,
                code,
                held_until,
                doc["fee_inr"],
                note_text,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise ApiError(
            409,
            "SLOT_TAKEN",
            "That slot is already held or booked.",
            details={"alternative_slots": avail["free_slots"][:4]},
        ) from exc

    row = conn.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,)).fetchone()
    return {"appointment": dict(row), "confirmation_id": code}


@router.post("/appointments/confirm")
def confirm_appointment(
    body: ConfirmSlotRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (body.appointment_id, ctx.tenant_id)).fetchone()
    if not apt:
        raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    code = apt["confirmation_code"] or generate_ayur_code(conn, ctx.tenant_id)
    meeting_link = f"https://meet.google.com/sr-{apt['id'][-6:]}" if apt["mode"] == "online" else None
    conn.execute(
        "UPDATE appointments SET status = 'confirmed', confirmation_code = ?, meeting_link = COALESCE(meeting_link, ?) WHERE id = ?",
        (code, meeting_link, apt["id"]),
    )
    if apt["lead_id"]:
        conn.execute("UPDATE leads SET stage = 'booked', next_action = 'Send reminder before visit' WHERE id = ?", (apt["lead_id"],))
    updated = conn.execute("SELECT * FROM appointments WHERE id = ?", (apt["id"],)).fetchone()
    return {"appointment": dict(updated), "confirmation_id": code}


@router.post("/appointments/{appointment_id}/reschedule")
def reschedule_appointment(
    appointment_id: str,
    body: RescheduleRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (appointment_id, ctx.tenant_id)).fetchone()
    if not apt:
        raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    doc = resolve_doctor_strict(conn, ctx.tenant_id, doctor_id=body.doctor_id or apt["doctor_id"], doctor_name=body.doctor_name)
    target_date, parsed_time = parse_date_time_ist(body.date)
    new_time = body.time_label.strip() or parsed_time or "10:00"

    avail = compute_slots_for_date(conn, tenant_id=ctx.tenant_id, doctor_id=doc["id"], branch_id=apt["branch_id"], date_str=target_date)
    if not avail["slots"] or avail["on_leave"]:
        raise ApiError(409, "SLOT_TAKEN", "Selected doctor is not available on that date.", details={"alternative_slots": avail["free_slots"][:4]})
    if has_collision(conn, ctx.tenant_id, doc["id"], target_date, new_time, exclude_appointment_id=appointment_id):
        raise ApiError(409, "SLOT_TAKEN", "Requested reschedule slot overlaps with another booking.", details={"alternative_slots": avail["free_slots"][:4]})

    try:
        conn.execute(
            "UPDATE appointments SET doctor_id = ?, date = ?, time_label = ? WHERE id = ?",
            (doc["id"], target_date, new_time, appointment_id),
        )
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, "SLOT_TAKEN", "Requested reschedule slot is already taken.", details={"alternative_slots": avail["free_slots"][:4]}) from exc
    updated = conn.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
    return {"appointment": dict(updated)}


@router.post("/appointments/{appointment_id}/cancel")
def cancel_appointment(
    appointment_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (appointment_id, ctx.tenant_id)).fetchone()
    if not apt:
        raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (appointment_id,))
    return {"ok": True}


@router.post("/appointments/{appointment_id}/check-in")
def check_in_appointment(
    appointment_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (appointment_id, ctx.tenant_id)).fetchone()
    if not apt:
        raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    conn.execute("UPDATE appointments SET status = 'checked_in' WHERE id = ?", (appointment_id,))
    if apt["lead_id"]:
        conn.execute("UPDATE leads SET stage = 'visited' WHERE id = ?", (apt["lead_id"],))
    return {"status": "checked_in"}


@router.post("/appointments/{appointment_id}/no-show")
def mark_no_show(
    appointment_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    apt = conn.execute("SELECT * FROM appointments WHERE id = ? AND tenant_id = ?", (appointment_id, ctx.tenant_id)).fetchone()
    if not apt:
        raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Appointment not found.")
    conn.execute("UPDATE appointments SET status = 'no_show' WHERE id = ?", (appointment_id,))
    return {"status": "no_show"}
