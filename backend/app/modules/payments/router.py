from datetime import datetime, timedelta, timezone
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles
from app.integrations.payments.gateways import PaymentGatewayClient
from app.modules.appointments.slot_service import (
    compute_slots_for_date,
    generate_ayur_code,
    has_collision,
    parse_date_time_ist,
    resolve_doctor_strict,
)

router = APIRouter(tags=["payments"])


class CreatePaymentLinkRequest(BaseModel):
    branch_id: str
    doctor_id: str | None = None
    doctor_name: str | None = None
    lead_id: str | None = None
    patient_name: str
    country: str = "India"
    time_local: str = ""
    date: str
    time_label: str


class OfflinePaymentRequest(BaseModel):
    note: str = "Paid via clinic front-desk UPI/cash"


class RefundRequestBody(BaseModel):
    reason: str = "Patient requested cancellation/refund"


def _serialize_payment(row: sqlite3.Row) -> dict:
    return dict(row) | {
        "amount_label": f"₹{row['amount']:.2f}" if row["currency"] == "INR" else f"${row['amount']:.2f}",
    }


@router.get("/payments")
def list_payments(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute(
        "SELECT * FROM payments WHERE tenant_id = ? ORDER BY created_at DESC",
        (ctx.tenant_id,),
    ).fetchall()
    return {"items": [_serialize_payment(r) for r in rows]}


def get_payment_gateway_client() -> PaymentGatewayClient:
    return PaymentGatewayClient()


@router.post("/payments/links", status_code=201)
async def create_payment_link(
    body: CreatePaymentLinkRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
    gw: PaymentGatewayClient = Depends(get_payment_gateway_client),
):
    branch = conn.execute("SELECT * FROM branches WHERE id = ? AND tenant_id = ?", (body.branch_id, ctx.tenant_id)).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")
    if branch["status"] != "open":
        raise ApiError(409, "BRANCH_NOT_OPEN", f"Bookings for {branch['name']} open on {branch['opens_on'] or 'a later date'}.")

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
    if not avail["bookable"] or slot_time not in avail["free_slots"] or has_collision(conn, ctx.tenant_id, doc["id"], target_date, slot_time):
        raise ApiError(409, "SLOT_TAKEN", "Requested online slot is unavailable.", details={"alternative_slots": avail["free_slots"][:4]})

    is_india = body.country.strip().lower() in {"india", "in"}
    gateway = "razorpay" if is_india else "paypal"
    currency = "INR" if is_india else "USD"
    # Fee is read strictly from doctor record — never client-supplied
    amount = float(doc["fee_inr"] if is_india else doc["fee_usd"])

    held_until = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    apt_id = f"apt-{uuid4().hex[:8]}"
    code = generate_ayur_code(conn, ctx.tenant_id)
    conn.execute(
        """
        INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, date, time_label, mode, status, confirmation_code, held_until, fee_amount, fee_currency, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'online', 'held', ?, ?, ?, ?, ?)
        """,
        (apt_id, ctx.tenant_id, body.branch_id, doc["id"], body.lead_id, body.patient_name.strip(), target_date, slot_time, code, held_until, amount, currency, f"Confirmation: {code} | Online payment held 30 min"),
    )

    pay_id = f"pay-{uuid4().hex[:8]}"
    if gateway == "razorpay":
        order_id, link_url = await gw.create_razorpay_link(
            amount_inr=amount,
            patient_name=body.patient_name.strip(),
            reference_id=code,
        )
    else:
        order_id, link_url = await gw.create_paypal_order(
            amount_usd=amount,
            patient_name=body.patient_name.strip(),
            reference_id=code,
        )
    time_ist_label = f"{target_date} · {slot_time} IST"
    local_label = body.time_local.strip() or time_ist_label

    conn.execute(
        """
        INSERT INTO payments (id, tenant_id, branch_id, appointment_id, lead_id, doctor_id, doctor_name, patient_name, country, time_ist, time_local, gateway, provider_order_id, payment_link, amount, currency, status, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'awaiting_payment', ?)
        """,
        (pay_id, ctx.tenant_id, body.branch_id, apt_id, body.lead_id, doc["id"], doc["name"], body.patient_name.strip(), body.country.strip(), time_ist_label, local_label, gateway, order_id, link_url, amount, currency, held_until),
    )

    patient_token = f"pt-{uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO patient_links (token, tenant_id, payment_id, appointment_id, lead_id, patient_name, doctor_name, time_ist, time_local, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (patient_token, ctx.tenant_id, pay_id, apt_id, body.lead_id, body.patient_name.strip(), doc["name"], time_ist_label, local_label, held_until),
    )

    pay_row = conn.execute("SELECT * FROM payments WHERE id = ?", (pay_id,)).fetchone()
    return {
        "payment": _serialize_payment(pay_row),
        "appointment_id": apt_id,
        "confirmation_id": code,
        "patient_token": patient_token,
        "patient_portal_path": f"/p/{patient_token}",
    }


@router.post("/payments/expire-holds")
def expire_unpaid_holds(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    now_iso = datetime.now(timezone.utc).isoformat()
    expired_apts = conn.execute(
        """
        SELECT a.*, p.id AS payment_id
        FROM appointments a
        LEFT JOIN payments p ON p.appointment_id = a.id
        WHERE a.tenant_id = ? AND a.status = 'held' AND a.held_until IS NOT NULL AND a.held_until <= ?
        """,
        (ctx.tenant_id, now_iso),
    ).fetchall()

    released_ids: list[str] = []
    for row in expired_apts:
        conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (row["id"],))
        if row["payment_id"]:
            conn.execute("UPDATE payments SET status = 'expired' WHERE id = ? AND status = 'awaiting_payment'", (row["payment_id"],))
        if row["lead_id"]:
            owner = conn.execute("SELECT owner_id FROM leads WHERE id = ?", (row["lead_id"],)).fetchone()
            owner_id = (owner and owner["owner_id"]) or ctx.user_id
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, ?, ?, 'Within 30 min')",
                (f"tsk-exp-{uuid4().hex[:6]}", ctx.tenant_id, row["lead_id"], row["branch_id"], owner_id, f"Follow up expired online hold for {row['patient_name']}"),
            )
        released_ids.append(row["id"])

    return {"released_count": len(released_ids), "released_appointment_ids": released_ids}


@router.post("/payments/{payment_id}/resend-link")
def resend_payment_link(
    payment_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    pay = conn.execute("SELECT * FROM payments WHERE id = ? AND tenant_id = ?", (payment_id, ctx.tenant_id)).fetchone()
    if not pay:
        raise ApiError(404, "PAYMENT_NOT_FOUND", "Payment record not found.")

    if pay["status"] == "expired" and pay["appointment_id"]:
        apt = conn.execute("SELECT * FROM appointments WHERE id = ?", (pay["appointment_id"],)).fetchone()
        if apt:
            if has_collision(conn, ctx.tenant_id, apt["doctor_id"], apt["date"], apt["time_label"]):
                raise ApiError(409, "SLOT_TAKEN", "Previous hold expired and slot has now been booked by someone else.")
            new_expiry = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
            conn.execute("UPDATE appointments SET status = 'held', held_until = ? WHERE id = ?", (new_expiry, apt["id"]))
            conn.execute("UPDATE payments SET status = 'awaiting_payment', expires_at = ? WHERE id = ?", (new_expiry, payment_id))
            return {"payment_link": pay["payment_link"], "status": "awaiting_payment", "expires_at": new_expiry}

    return {"payment_link": pay["payment_link"], "status": pay["status"], "expires_at": pay["expires_at"]}


@router.post("/payments/{payment_id}/offline")
def record_offline_payment(
    payment_id: str,
    body: OfflinePaymentRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    pay = conn.execute("SELECT * FROM payments WHERE id = ? AND tenant_id = ?", (payment_id, ctx.tenant_id)).fetchone()
    if not pay:
        raise ApiError(404, "PAYMENT_NOT_FOUND", "Payment record not found.")
    if not body.note.strip():
        raise ApiError(422, "NOTE_REQUIRED", "Recording an offline payment requires a note.")

    meet_link = pay["meeting_link"] or f"https://meet.google.com/sr-{payment_id[-6:]}"
    conn.execute(
        "UPDATE payments SET gateway = 'offline', status = 'upcoming', offline_note = ?, meeting_link = ? WHERE id = ?",
        (body.note.strip(), meet_link, payment_id),
    )
    if pay["appointment_id"]:
        conn.execute("UPDATE appointments SET status = 'confirmed', meeting_link = ? WHERE id = ?", (meet_link, pay["appointment_id"]))
    if pay["lead_id"]:
        conn.execute("UPDATE leads SET stage = 'booked' WHERE id = ?", (pay["lead_id"],))

    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Recorded Offline Payment",
        entity="payment",
        entity_id=payment_id,
        data={"note": body.note},
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    return {"payment": _serialize_payment(updated)}


@router.post("/payments/{payment_id}/refund-request")
def request_refund(
    payment_id: str,
    body: RefundRequestBody,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    pay = conn.execute("SELECT * FROM payments WHERE id = ? AND tenant_id = ?", (payment_id, ctx.tenant_id)).fetchone()
    if not pay:
        raise ApiError(404, "PAYMENT_NOT_FOUND", "Payment record not found.")
    conn.execute(
        "UPDATE payments SET status = 'refund_requested', refund_reason = ? WHERE id = ?",
        (body.reason.strip(), payment_id),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Requested Payment Refund",
        entity="payment",
        entity_id=payment_id,
        data={"reason": body.reason},
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    return {"payment": _serialize_payment(updated)}


@router.post("/payments/{payment_id}/refund-approve")
def approve_refund(
    payment_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    pay = conn.execute("SELECT * FROM payments WHERE id = ? AND tenant_id = ?", (payment_id, ctx.tenant_id)).fetchone()
    if not pay:
        raise ApiError(404, "PAYMENT_NOT_FOUND", "Payment record not found.")
    conn.execute("UPDATE payments SET status = 'refunded' WHERE id = ?", (payment_id,))
    if pay["appointment_id"]:
        conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (pay["appointment_id"],))
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Approved Payment Refund",
        entity="payment",
        entity_id=payment_id,
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    return {"payment": _serialize_payment(updated)}
