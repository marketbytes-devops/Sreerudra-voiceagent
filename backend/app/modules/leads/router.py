import sqlite3
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db, normalize_phone_e164
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, enforce_branch_scope, get_current_user, require_roles

router = APIRouter(tags=["leads"])


def _mask_phone(phone: str, role: str) -> str:
    if role != "marketing":
        return phone
    if len(phone) <= 6:
        return "••••••"
    return f"{phone[:4]} •••• {phone[-3:]}"


def suggest_lead_priority(concern: str, source: str = "") -> str:
    """LM-6: Suggest hot / warm / cold priority from enquiry urgency and channel."""
    text = f"{concern} {source}".lower()
    if any(k in text for k in ("severe", "pain", "emergency", "stroke", "cancer", "fistula", "book", "panchakarma", "meta", "missed", "tomorrow", "urgent", "ip", "വേദന")):
        return "hot"
    if any(k in text for k in ("kochi", "opening soon", "later", "next month", "general info", "enquire later")):
        return "cold"
    return "warm"


class CreateLeadRequest(BaseModel):
    name: str
    phone: str
    patient_name: str | None = None
    relation: str = "Self"
    branch_id: str
    source: str = "walk_in"
    source_detail: str = ""
    concern: str = ""
    language: Literal["ml", "en"] = "ml"
    priority: Literal["hot", "warm", "cold"] = "warm"
    owner_id: str | None = None
    next_action: str = "First contact call"
    next_action_due: str = "Today · within 30 min"
    consent_whatsapp: bool = True


class UpdateLeadRequest(BaseModel):
    stage: Literal["new", "reached", "contacting", "qualified", "booked", "visited", "follow_up", "nurture", "won", "lost"] | None = None
    priority: Literal["hot", "warm", "cold"] | None = None
    owner_id: str | None = None
    next_action: str | None = None
    next_action_due: str | None = None
    close_reason: str | None = None
    close_note: str | None = None


class CloseLeadRequest(BaseModel):
    close_reason: str
    close_note: str = ""


class AssignLeadRequest(BaseModel):
    owner_id: str
    next_action: str | None = None


class MergeLeadRequest(BaseModel):
    duplicate_lead_id: str


class ImportRow(BaseModel):
    name: str
    phone: str
    branch_id: str
    concern: str = ""
    source: str = "excel_import"


class ImportLeadsRequest(BaseModel):
    rows: list[ImportRow]
    commit: bool = False


def _serialize_lead(conn: sqlite3.Connection, row: sqlite3.Row, role: str) -> dict:
    touches = conn.execute(
        "SELECT id, kind, title, detail, actor, call_id, created_at FROM lead_touches WHERE lead_id = ? AND tenant_id = ? ORDER BY created_at DESC",
        (row["id"], row["tenant_id"]),
    ).fetchall()
    patients = []
    if row["contact_id"]:
        patients = [
            dict(p)
            for p in conn.execute(
                "SELECT id, name, relation FROM patients WHERE contact_id = ? AND tenant_id = ?",
                (row["contact_id"], row["tenant_id"]),
            ).fetchall()
        ]
    return {
        "id": row["id"],
        "tenant_id": row["tenant_id"],
        "branch_id": row["branch_id"],
        "lead_no": row["lead_no"],
        "name": row["name"],
        "phone": _mask_phone(row["phone"], role),
        "language": row["language"],
        "country": row["country"],
        "local_time_label": row["local_time_label"],
        "source": row["source"],
        "source_detail": row["source_detail"],
        "concern": row["concern"],
        "stage": row["stage"],
        "priority": row["priority"],
        "owner_id": row["owner_id"],
        "next_action": row["next_action"],
        "next_action_due": row["next_action_due"],
        "close_reason": row["close_reason"],
        "close_note": row["close_note"],
        "opted_out": bool(row["opted_out"]),
        "consent_whatsapp": bool(row["consent_whatsapp"]),
        "ai_summary": row["ai_summary"],
        "patients": patients,
        "timeline": [dict(t) for t in touches],
        "created_at": row["created_at"],
    }


def _create_or_dedup_lead(
    conn: sqlite3.Connection,
    *,
    tenant_id: str,
    branch_id: str,
    name: str,
    phone: str,
    patient_name: str | None,
    relation: str,
    source: str,
    source_detail: str,
    concern: str,
    language: str,
    priority: str,
    owner_id: str,
    next_action: str,
    next_action_due: str,
    consent_whatsapp: bool,
    actor_name: str,
) -> tuple[sqlite3.Row, bool]:
    phone_e164 = normalize_phone_e164(phone)
    if not phone_e164:
        raise ApiError(422, "INVALID_PHONE", "Valid phone number is required.")

    contact = conn.execute(
        "SELECT * FROM contacts WHERE tenant_id = ? AND phone_e164 = ?",
        (tenant_id, phone_e164),
    ).fetchone()
    if not contact:
        contact_id = f"cnt-{uuid4().hex[:8]}"
        conn.execute(
            "INSERT INTO contacts (id, tenant_id, phone_e164, language, consent_whatsapp) VALUES (?, ?, ?, ?, ?)",
            (contact_id, tenant_id, phone_e164, language, int(consent_whatsapp)),
        )
        contact = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()

    target_patient_name = (patient_name or name).strip()
    patient = conn.execute(
        "SELECT * FROM patients WHERE tenant_id = ? AND contact_id = ? AND lower(name) = lower(?)",
        (tenant_id, contact["id"], target_patient_name),
    ).fetchone()
    if not patient:
        patient_id = f"pat-{uuid4().hex[:8]}"
        conn.execute(
            "INSERT INTO patients (id, tenant_id, contact_id, name, relation) VALUES (?, ?, ?, ?, ?)",
            (patient_id, tenant_id, contact["id"], target_patient_name, relation),
        )
        patient = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()

    existing_open = conn.execute(
        """
        SELECT * FROM leads
        WHERE tenant_id = ? AND contact_id = ? AND patient_id = ? AND stage NOT IN ('visited', 'lost')
        """,
        (tenant_id, contact["id"], patient["id"]),
    ).fetchone()

    if existing_open:
        conn.execute(
            """
            INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor)
            VALUES (?, ?, ?, 'system', ?, ?, ?)
            """,
            (
                f"tl-{uuid4().hex[:8]}",
                tenant_id,
                existing_open["id"],
                f"Repeat Enquiry ({source})",
                concern or source_detail or "Matched existing phone number — attached touch.",
                actor_name,
            ),
        )
        return existing_open, True

    max_no = conn.execute("SELECT COALESCE(MAX(lead_no), 1000) AS m FROM leads WHERE tenant_id = ?", (tenant_id,)).fetchone()["m"]
    resolved_priority = suggest_lead_priority(concern, source) if priority == "auto" else priority
    lead_id = f"lead-{uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO leads (id, tenant_id, branch_id, contact_id, patient_id, lead_no, name, phone, language, source, source_detail, concern, stage, priority, owner_id, next_action, next_action_due, opted_out, consent_whatsapp, ai_summary)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            lead_id,
            tenant_id,
            branch_id,
            contact["id"],
            patient["id"],
            int(max_no) + 1,
            target_patient_name,
            phone.strip(),
            language,
            source,
            source_detail or f"Quick add ({source})",
            concern,
            resolved_priority,
            owner_id,
            next_action.strip(),
            next_action_due,
            contact["opted_out"],
            int(consent_whatsapp),
            f"Captured from {source}.",
        ),
    )
    conn.execute(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'system', ?, ?, ?)",
        (f"tl-{uuid4().hex[:8]}", tenant_id, lead_id, "Lead Created", f"{concern or 'Enquiry'} via {source}", actor_name),
    )
    created = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return created, False


@router.get("/leads")
def list_leads(
    branch_id: str | None = None,
    stage: str | None = None,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    sql = "SELECT * FROM leads WHERE tenant_id = ?"
    params: list[str] = [ctx.tenant_id]
    if ctx.role not in {"management", "marketing", "platform_admin"} and ctx.branch_ids:
        placeholders = ",".join("?" for _ in ctx.branch_ids)
        sql += f" AND branch_id IN ({placeholders})"
        params.extend(ctx.branch_ids)
    if branch_id and branch_id != "all":
        sql += " AND branch_id = ?"
        params.append(branch_id)
    if stage:
        sql += " AND stage = ?"
        params.append(stage)
    sql += " ORDER BY lead_no DESC"
    rows = conn.execute(sql, params).fetchall()
    return {"items": [_serialize_lead(conn, r, ctx.role) for r in rows]}


@router.get("/leads/export")
def export_leads(
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM leads WHERE tenant_id = ? ORDER BY lead_no DESC", (ctx.tenant_id,)).fetchall()
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Exported Patient Leads CSV",
        entity="lead",
        entity_id="bulk",
        data={"count": len(rows)},
        ip=request.client.host if request.client else None,
    )
    return {"items": [_serialize_lead(conn, r, ctx.role) for r in rows]}


@router.post("/leads", status_code=201)
def create_lead(
    body: CreateLeadRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    enforce_branch_scope(ctx, body.branch_id)
    if not body.next_action.strip():
        raise ApiError(422, "NEXT_ACTION_REQUIRED", "Every open lead requires a next action.")
    owner_id = body.owner_id or ctx.user_id
    lead, deduplicated = _create_or_dedup_lead(
        conn,
        tenant_id=ctx.tenant_id,
        branch_id=body.branch_id,
        name=body.name.strip(),
        phone=body.phone,
        patient_name=body.patient_name,
        relation=body.relation,
        source=body.source,
        source_detail=body.source_detail,
        concern=body.concern,
        language=body.language,
        priority=body.priority,
        owner_id=owner_id,
        next_action=body.next_action,
        next_action_due=body.next_action_due,
        consent_whatsapp=body.consent_whatsapp,
        actor_name=ctx.user_name,
    )
    return {"lead": _serialize_lead(conn, lead, ctx.role), "deduplicated": deduplicated}


@router.get("/leads/{lead_id}")
def get_lead(
    lead_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    enforce_branch_scope(ctx, row["branch_id"])
    return {"lead": _serialize_lead(conn, row, ctx.role)}


@router.get("/leads/{lead_id}/timeline")
def get_lead_timeline(
    lead_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    touches = conn.execute(
        "SELECT id, kind, title, detail, actor, call_id, created_at FROM lead_touches WHERE lead_id = ? AND tenant_id = ? ORDER BY created_at DESC",
        (lead_id, ctx.tenant_id),
    ).fetchall()
    return {"items": [dict(t) for t in touches]}


@router.patch("/leads/{lead_id}")
def update_lead(
    lead_id: str,
    body: UpdateLeadRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    enforce_branch_scope(ctx, row["branch_id"])

    new_stage = body.stage or row["stage"]
    new_owner = body.owner_id if body.owner_id is not None else row["owner_id"]
    new_next = body.next_action if body.next_action is not None else row["next_action"]
    new_reason = body.close_reason if body.close_reason is not None else row["close_reason"]
    new_note = body.close_note if body.close_note is not None else row["close_note"]

    if new_stage != "lost" and (not new_owner or not (new_next or "").strip()):
        raise ApiError(422, "OPEN_LEAD_INCOMPLETE", "Open leads must have an owner and next action.")
    if new_stage == "lost":
        if not (new_reason or "").strip():
            raise ApiError(422, "CLOSE_REASON_REQUIRED", "Closing a lead as lost requires a close reason.")
        if new_reason == "OTHER" and not (new_note or "").strip():
            raise ApiError(422, "CLOSE_NOTE_REQUIRED", "Close reason OTHER requires an explanation note.")

    conn.execute(
        """
        UPDATE leads
        SET stage = ?, priority = ?, owner_id = ?, next_action = ?, next_action_due = ?, close_reason = ?, close_note = ?
        WHERE id = ? AND tenant_id = ?
        """,
        (
            new_stage,
            body.priority or row["priority"],
            new_owner,
            new_next,
            body.next_action_due if body.next_action_due is not None else row["next_action_due"],
            new_reason if new_stage == "lost" else None,
            new_note if new_stage == "lost" else None,
            lead_id,
            ctx.tenant_id,
        ),
    )
    updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return {"lead": _serialize_lead(conn, updated, ctx.role)}


@router.post("/leads/{lead_id}/assign")
def assign_lead(
    lead_id: str,
    body: AssignLeadRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    owner = conn.execute("SELECT id, name FROM users WHERE id = ? AND tenant_id = ? AND is_active = 1", (body.owner_id, ctx.tenant_id)).fetchone()
    if not owner:
        raise ApiError(404, "USER_NOT_FOUND", "Target owner not found or inactive.")
    next_act = body.next_action or row["next_action"] or "Follow up"
    conn.execute("UPDATE leads SET owner_id = ?, next_action = ? WHERE id = ?", (owner["id"], next_act, lead_id))
    conn.execute(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'system', 'Lead Assigned', ?, ?)",
        (f"tl-{uuid4().hex[:8]}", ctx.tenant_id, lead_id, f"Assigned to {owner['name']}.", ctx.user_name),
    )
    updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return {"lead": _serialize_lead(conn, updated, ctx.role)}


@router.post("/leads/{lead_id}/close")
def close_lead(
    lead_id: str,
    body: CloseLeadRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not body.close_reason.strip():
        raise ApiError(422, "CLOSE_REASON_REQUIRED", "Close reason is required.")
    if body.close_reason.strip() == "OTHER" and not body.close_note.strip():
        raise ApiError(422, "CLOSE_NOTE_REQUIRED", "Note is required when reason is OTHER.")

    row = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    conn.execute(
        "UPDATE leads SET stage = 'lost', close_reason = ?, close_note = ? WHERE id = ?",
        (body.close_reason.strip(), body.close_note.strip(), lead_id),
    )
    conn.execute(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'system', 'Lead Closed', ?, ?)",
        (f"tl-{uuid4().hex[:8]}", ctx.tenant_id, lead_id, f"Reason: {body.close_reason} {body.close_note}", ctx.user_name),
    )
    updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return {"lead": _serialize_lead(conn, updated, ctx.role)}


@router.post("/leads/{lead_id}/merge")
def merge_lead(
    lead_id: str,
    body: MergeLeadRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if lead_id == body.duplicate_lead_id:
        raise ApiError(422, "INVALID_MERGE", "Cannot merge a lead into itself.")
    primary = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    dup = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (body.duplicate_lead_id, ctx.tenant_id)).fetchone()
    if not primary or not dup:
        raise ApiError(404, "LEAD_NOT_FOUND", "Primary or duplicate lead not found.")

    conn.execute("UPDATE lead_touches SET lead_id = ? WHERE lead_id = ? AND tenant_id = ?", (lead_id, dup["id"], ctx.tenant_id))
    conn.execute("UPDATE tasks SET lead_id = ? WHERE lead_id = ? AND tenant_id = ?", (lead_id, dup["id"], ctx.tenant_id))
    conn.execute("UPDATE appointments SET lead_id = ? WHERE lead_id = ? AND tenant_id = ?", (lead_id, dup["id"], ctx.tenant_id))
    conn.execute("DELETE FROM leads WHERE id = ? AND tenant_id = ?", (dup["id"], ctx.tenant_id))
    conn.execute(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'system', ?, ?, ?)",
        (f"tl-{uuid4().hex[:8]}", ctx.tenant_id, lead_id, f"Merged duplicate #{dup['lead_no']}", f"Folded {dup['name']} ({dup['phone']})", ctx.user_name),
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Merged Duplicate Lead",
        entity="lead",
        entity_id=lead_id,
        data={"duplicate_lead_id": dup["id"], "duplicate_lead_no": dup["lead_no"]},
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return {"lead": _serialize_lead(conn, updated, ctx.role)}


@router.post("/leads/{lead_id}/opt-out")
def toggle_opt_out(
    lead_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (lead_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    next_val = 0 if row["opted_out"] else 1
    conn.execute("UPDATE leads SET opted_out = ? WHERE id = ?", (next_val, lead_id))
    if row["contact_id"]:
        conn.execute("UPDATE contacts SET opted_out = ? WHERE id = ?", (next_val, row["contact_id"]))
    conn.execute("UPDATE conversations SET opted_out = ? WHERE lead_id = ? AND tenant_id = ?", (next_val, lead_id, ctx.tenant_id))
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Updated Opt-Out",
        entity="lead",
        entity_id=lead_id,
        data={"opted_out": bool(next_val)},
        ip=request.client.host if request.client else None,
    )
    updated = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return {"lead": _serialize_lead(conn, updated, ctx.role)}


@router.post("/leads/import")
def import_leads(
    body: ImportLeadsRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    duplicates: list[dict] = []
    rejected: list[dict] = []
    created_ids: list[str] = []

    for idx, item in enumerate(body.rows, start=1):
        norm = normalize_phone_e164(item.phone)
        if not item.name.strip() or len(norm) < 10:
            rejected.append({"row": idx, "name": item.name, "phone": item.phone, "reason": "Missing name or invalid phone"})
            continue
        existing = conn.execute(
            "SELECT id FROM contacts WHERE tenant_id = ? AND phone_e164 = ?",
            (ctx.tenant_id, norm),
        ).fetchone()
        if existing:
            duplicates.append({"row": idx, "name": item.name, "phone": norm})
            if not body.commit:
                continue
        if body.commit:
            lead, _ = _create_or_dedup_lead(
                conn,
                tenant_id=ctx.tenant_id,
                branch_id=item.branch_id,
                name=item.name.strip(),
                phone=item.phone,
                patient_name=item.name.strip(),
                relation="Self",
                source=item.source,
                source_detail="Historical Excel/CSV import (no auto-outreach)",
                concern=item.concern,
                language="ml",
                priority="warm",
                owner_id=ctx.user_id,
                next_action="Review imported history",
                next_action_due="Tomorrow · 10:00 IST",
                consent_whatsapp=False,
                actor_name=ctx.user_name,
            )
            created_ids.append(lead["id"])

    return {
        "committed": body.commit,
        "total_rows": len(body.rows),
        "created_count": len(created_ids),
        "duplicate_count": len(duplicates),
        "duplicates": duplicates,
        "rejected": rejected,
    }
