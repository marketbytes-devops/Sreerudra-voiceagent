from datetime import datetime, timezone
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles

router = APIRouter(tags=["billing"])


class RecordUsageRequest(BaseModel):
    metric: str
    units: float


class GenerateInvoiceRequest(BaseModel):
    period: str = "Dec 2026"
    financial_year: int = 2026


class PlanChangeRequest(BaseModel):
    requested_plan: str = "Enterprise Hospital Plan"


class DunningFailureRequest(BaseModel):
    invoice_id: str
    reason: str = "Card / Auto-debit declined"


@router.get("/billing")
def get_billing(
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sub = conn.execute(
        """
        SELECT s.*, p.name AS plan_name, p.monthly_inr, p.ai_minutes_limit, p.whatsapp_limit, p.users_limit, p.branches_limit, p.overage_rate_inr
        FROM subscriptions s
        JOIN plans p ON p.id = s.plan_id
        WHERE s.tenant_id = ?
        """,
        (ctx.tenant_id,),
    ).fetchone()
    if not sub:
        raise ApiError(404, "SUBSCRIPTION_NOT_FOUND", "No subscription found for tenant.")

    ai_used = conn.execute(
        "SELECT COALESCE(SUM(units), 0) AS total FROM usage_events WHERE tenant_id = ? AND metric = 'ai_minutes'",
        (ctx.tenant_id,),
    ).fetchone()["total"]
    wa_used = conn.execute(
        "SELECT COALESCE(SUM(units), 0) AS total FROM usage_events WHERE tenant_id = ? AND metric = 'whatsapp_messages'",
        (ctx.tenant_id,),
    ).fetchone()["total"]
    users_count = conn.execute("SELECT COUNT(*) AS c FROM users WHERE tenant_id = ? AND is_active = 1", (ctx.tenant_id,)).fetchone()["c"]
    branches_count = conn.execute("SELECT COUNT(*) AS c FROM branches WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()["c"]

    ai_pct = round((ai_used / max(sub["ai_minutes_limit"], 1)) * 100)
    invoices = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM invoices WHERE tenant_id = ? ORDER BY financial_year DESC, seq_no DESC",
            (ctx.tenant_id,),
        ).fetchall()
    ]
    return {
        "subscription": dict(sub),
        "meters": {
            "ai_minutes": {"used": int(ai_used), "limit": sub["ai_minutes_limit"], "pct": ai_pct, "warning_80_pct": ai_pct >= 80},
            "whatsapp_messages": {"used": int(wa_used), "limit": sub["whatsapp_limit"]},
            "users": {"used": users_count, "limit": sub["users_limit"]},
            "branches": {"used": branches_count, "limit": sub["branches_limit"]},
        },
        "invoices": invoices,
    }


@router.post("/billing/usage", status_code=201)
def record_usage(
    body: RecordUsageRequest,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if body.metric not in {"ai_minutes", "whatsapp_messages"}:
        raise ApiError(422, "INVALID_METRIC", "Metric must be ai_minutes or whatsapp_messages.")
    ue_id = f"ue-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO usage_events (id, tenant_id, metric, units) VALUES (?, ?, ?, ?)",
        (ue_id, ctx.tenant_id, body.metric, body.units),
    )
    return {"id": ue_id, "metric": body.metric, "units": body.units}


@router.post("/billing/invoices/generate", status_code=201)
def generate_invoice(
    body: GenerateInvoiceRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sub = conn.execute(
        """
        SELECT s.*, p.monthly_inr, p.ai_minutes_limit, p.overage_rate_inr
        FROM subscriptions s JOIN plans p ON p.id = s.plan_id
        WHERE s.tenant_id = ?
        """,
        (ctx.tenant_id,),
    ).fetchone()
    if not sub:
        raise ApiError(404, "SUBSCRIPTION_NOT_FOUND", "Subscription not found.")

    ai_used = conn.execute(
        "SELECT COALESCE(SUM(units), 0) AS total FROM usage_events WHERE tenant_id = ? AND metric = 'ai_minutes'",
        (ctx.tenant_id,),
    ).fetchone()["total"]
    overage_mins = max(0.0, float(ai_used) - float(sub["ai_minutes_limit"]))
    taxable = round(float(sub["monthly_inr"]) + overage_mins * float(sub["overage_rate_inr"]), 2)
    gst_rate = 18.0
    gst_inr = round(taxable * 0.18, 2)
    total_inr = round(taxable + gst_inr, 2)

    last_seq = conn.execute(
        "SELECT COALESCE(MAX(seq_no), 0) AS m FROM invoices WHERE tenant_id = ? AND financial_year = ?",
        (ctx.tenant_id, body.financial_year),
    ).fetchone()["m"]
    seq_no = int(last_seq) + 1
    invoice_no = f"SR-{body.financial_year}-{seq_no:03d}"
    inv_id = f"inv-{uuid4().hex[:8]}"

    conn.execute(
        """
        INSERT INTO invoices (id, tenant_id, financial_year, seq_no, invoice_no, period, taxable_inr, gst_rate, gst_inr, total_inr, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'issued')
        """,
        (inv_id, ctx.tenant_id, body.financial_year, seq_no, invoice_no, body.period, taxable, gst_rate, gst_inr, total_inr),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Generated GST Invoice",
        entity="invoice",
        entity_id=invoice_no,
        data={"taxable_inr": taxable, "gst_inr": gst_inr, "total_inr": total_inr},
        ip=request.client.host if request.client else None,
    )
    row = conn.execute("SELECT * FROM invoices WHERE id = ?", (inv_id,)).fetchone()
    return {"invoice": dict(row)}


@router.get("/billing/invoices/{invoice_id}/pdf")
def download_invoice_pdf(
    invoice_id: str,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    inv = conn.execute(
        "SELECT * FROM invoices WHERE id = ? AND tenant_id = ?",
        (invoice_id, ctx.tenant_id),
    ).fetchone()
    if not inv:
        raise ApiError(404, "INVOICE_NOT_FOUND", "Invoice not found.")

    text_lines = [
        "MarketBytes WebWorks - Tax Invoice",
        f"Invoice No: {inv['invoice_no']}",
        f"Period: {inv['period']}",
        f"Taxable Amount: INR {inv['taxable_inr']:.2f}",
        f"GST ({inv['gst_rate']:.0f}%): INR {inv['gst_inr']:.2f}",
        f"Total Amount: INR {inv['total_inr']:.2f}",
        f"Status: {inv['status'].upper()}",
    ]
    ops = "BT /F1 12 Tf 50 750 Td 18 TL " + " ".join(
        f"({line}) Tj T*" for line in text_lines
    ) + " ET"
    stream_bytes = ops.encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("latin-1") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))

    return Response(
        content=bytes(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv["invoice_no"]}.pdf"'},
    )


@router.post("/billing/dunning/record-failure")
def record_payment_failure(
    body: DunningFailureRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("platform_admin", "management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    inv = conn.execute("SELECT * FROM invoices WHERE id = ? AND tenant_id = ?", (body.invoice_id, ctx.tenant_id)).fetchone()
    if not inv:
        raise ApiError(404, "INVOICE_NOT_FOUND", "Invoice not found.")
    sub = conn.execute("SELECT * FROM subscriptions WHERE tenant_id = ?", (ctx.tenant_id,)).fetchone()
    attempts = int(sub["failed_retries"] or 0) + 1
    new_status = "suspended" if attempts >= 3 else "past_due"

    conn.execute(
        "INSERT INTO payment_retries (id, tenant_id, invoice_id, attempt_no, status, reason, attempted_at) VALUES (?, ?, ?, ?, 'failed', ?, ?)",
        (f"pr-{uuid4().hex[:8]}", ctx.tenant_id, body.invoice_id, attempts, body.reason, datetime.now(timezone.utc).isoformat()),
    )
    conn.execute("UPDATE subscriptions SET failed_retries = ?, status = ? WHERE tenant_id = ?", (attempts, new_status, ctx.tenant_id))
    conn.execute("UPDATE invoices SET status = 'overdue' WHERE id = ?", (body.invoice_id,))
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Recorded Billing Payment Failure",
        entity="subscription",
        entity_id=ctx.tenant_id,
        data={"attempt": attempts, "subscription_status": new_status},
        ip=request.client.host if request.client else None,
    )
    return {"attempt": attempts, "subscription_status": new_status}


@router.post("/billing/plan-change")
def request_plan_change(
    body: PlanChangeRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    conn.execute(
        "UPDATE subscriptions SET plan_change_requested = ? WHERE tenant_id = ?",
        (body.requested_plan, ctx.tenant_id),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Requested Plan Change",
        entity="subscription",
        entity_id=ctx.tenant_id,
        data={"requested_plan": body.requested_plan},
        ip=request.client.host if request.client else None,
    )
    return {"ok": True, "requested_plan": body.requested_plan, "status": "pending_approval"}
