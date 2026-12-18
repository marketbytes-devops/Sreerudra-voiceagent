import json
import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.database import get_db
from app.core.errors import ApiError

router = APIRouter(tags=["public_patient"])


class PatientActionRequest(BaseModel):
    action: Literal["confirm", "reschedule", "cancel"]


class PatientDocumentRequest(BaseModel):
    filename: str


@router.get("/public/patient/{token}")
def get_patient_portal(token: str, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT * FROM patient_links WHERE token = ?", (token,)).fetchone()
    if not row:
        raise ApiError(404, "PATIENT_LINK_NOT_FOUND", "Patient portal link is invalid or expired.")

    pay = conn.execute("SELECT status, amount, currency, gateway, meeting_link FROM payments WHERE id = ?", (row["payment_id"],)).fetchone() if row["payment_id"] else None
    lead = conn.execute("SELECT opted_out FROM leads WHERE id = ?", (row["lead_id"],)).fetchone() if row["lead_id"] else None
    apt = conn.execute("SELECT status FROM appointments WHERE id = ?", (row["appointment_id"],)).fetchone() if row["appointment_id"] else None

    return {
        "token": row["token"],
        "patient_name": row["patient_name"],
        "doctor_name": row["doctor_name"],
        "time_ist": row["time_ist"],
        "time_local": row["time_local"],
        "meeting_link": (pay["meeting_link"] if pay and pay["meeting_link"] else row["meeting_link"]),
        "payment_status": pay["status"] if pay else "upcoming",
        "appointment_status": apt["status"] if apt else "confirmed",
        "documents": json.loads(row["documents_json"] or "[]"),
        "opted_out": bool(lead["opted_out"]) if lead else False,
    }


@router.post("/public/patient/{token}/action")
def patient_booking_action(token: str, body: PatientActionRequest, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT * FROM patient_links WHERE token = ?", (token,)).fetchone()
    if not row:
        raise ApiError(404, "PATIENT_LINK_NOT_FOUND", "Patient portal link not found.")
    if row["appointment_id"] and body.action == "cancel":
        conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (row["appointment_id"],))
    if row["lead_id"]:
        conn.execute(
            "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'system', ?, ?, ?)",
            (f"tl-{uuid4().hex[:8]}", row["tenant_id"], row["lead_id"], f"Patient Link: {body.action}", f"Patient clicked {body.action} on portal.", row["patient_name"]),
        )
    return {"ok": True, "action": body.action}


@router.post("/public/patient/{token}/documents", status_code=201)
def upload_patient_document(token: str, body: PatientDocumentRequest, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT * FROM patient_links WHERE token = ?", (token,)).fetchone()
    if not row:
        raise ApiError(404, "PATIENT_LINK_NOT_FOUND", "Patient portal link not found.")
    docs = json.loads(row["documents_json"] or "[]")
    docs.append(body.filename.strip() or "report.pdf")
    conn.execute("UPDATE patient_links SET documents_json = ? WHERE token = ?", (json.dumps(docs), token))
    if row["payment_id"]:
        conn.execute("UPDATE payments SET documents_count = ? WHERE id = ?", (len(docs), row["payment_id"]))
    return {"ok": True, "documents": docs}


@router.post("/public/patient/{token}/opt-out")
def patient_opt_out(token: str, conn: sqlite3.Connection = Depends(get_db)):
    row = conn.execute("SELECT * FROM patient_links WHERE token = ?", (token,)).fetchone()
    if not row:
        raise ApiError(404, "PATIENT_LINK_NOT_FOUND", "Patient portal link not found.")
    if row["lead_id"]:
        conn.execute("UPDATE leads SET opted_out = 1 WHERE id = ?", (row["lead_id"],))
        conn.execute(
            "UPDATE contacts SET opted_out = 1 WHERE id IN (SELECT contact_id FROM leads WHERE id = ?)",
            (row["lead_id"],),
        )
        conn.execute("UPDATE conversations SET opted_out = 1 WHERE lead_id = ?", (row["lead_id"],))
    return {"ok": True, "opted_out": True}
