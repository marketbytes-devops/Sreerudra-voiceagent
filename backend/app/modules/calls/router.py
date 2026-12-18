import json
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, enforce_branch_scope, require_roles
from app.integrations.exotel.client import ExotelClient

router = APIRouter(tags=["calls"])


class RoutingRuleRequest(BaseModel):
    windows: list[dict]
    max_attempts_per_day: int = 2
    quiet_start: str = "20:00"
    quiet_end: str = "09:00"


class ClickToCallRequest(BaseModel):
    lead_id: str


@router.get("/branches/{branch_id}/routing")
def get_routing(
    branch_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM branch_routing_rules WHERE branch_id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    if not row:
        return {"branch_id": branch_id, "windows": [], "max_attempts_per_day": 2, "quiet_start": "20:00", "quiet_end": "09:00"}
    return {
        "branch_id": row["branch_id"],
        "windows": json.loads(row["windows_json"] or "[]"),
        "max_attempts_per_day": row["max_attempts_per_day"],
        "quiet_start": row["quiet_start"],
        "quiet_end": row["quiet_end"],
    }


@router.put("/branches/{branch_id}/routing")
def update_routing(
    branch_id: str,
    body: RoutingRuleRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    branch = conn.execute("SELECT * FROM branches WHERE id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")
    has_staff_only = any(w.get("mode") == "Staff only" for w in body.windows)
    if has_staff_only and not (branch["front_desk_phone"] or "").strip():
        raise ApiError(422, "FRONT_DESK_PHONE_REQUIRED", "Staff only mode requires a valid front-desk transfer number on the branch.")

    conn.execute(
        """
        INSERT INTO branch_routing_rules (branch_id, tenant_id, windows_json, max_attempts_per_day, quiet_start, quiet_end)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(branch_id) DO UPDATE SET
          windows_json = excluded.windows_json,
          max_attempts_per_day = excluded.max_attempts_per_day,
          quiet_start = excluded.quiet_start,
          quiet_end = excluded.quiet_end
        """,
        (branch_id, ctx.tenant_id, json.dumps(body.windows), body.max_attempts_per_day, body.quiet_start, body.quiet_end),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Updated Call Routing", entity="branch_routing", entity_id=branch_id, ip=request.client.host if request.client else None)
    return {"ok": True}


@router.post("/branches/{branch_id}/ai-pause")
def toggle_ai_pause(
    branch_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    enforce_branch_scope(ctx, branch_id)
    branch = conn.execute("SELECT * FROM branches WHERE id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")
    next_paused = 0 if branch["ai_paused"] else 1
    if next_paused == 1 and not (branch["front_desk_phone"] or "").strip():
        raise ApiError(422, "FRONT_DESK_PHONE_REQUIRED", "Cannot switch to Staff only / Pause AI without a front-desk phone number configured.")
    conn.execute("UPDATE branches SET ai_paused = ? WHERE id = ?", (next_paused, branch_id))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Toggled Branch AI Pause", entity="branch", entity_id=branch_id, data={"ai_paused": bool(next_paused)}, ip=request.client.host if request.client else None)
    return {"branch_id": branch_id, "ai_paused": bool(next_paused)}


def _call_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "branch_id": row["branch_id"],
        "lead_id": row["lead_id"],
        "caller_name": row["caller_name"],
        "phone": row["phone"],
        "direction": row["direction"],
        "language": row["language"],
        "handled_by": row["handled_by"],
        "status": row["status"],
        "outcome": row["outcome"],
        "duration_sec": row["duration_sec"],
        "summary": row["summary"],
        "transcript": json.loads(row["transcript_json"] or "[]"),
        "ai_actions": json.loads(row["ai_actions_json"] or "[]"),
        "recording_url": row["recording_url"],
        "unanswered_question": row["unanswered_question"],
        "flagged_for_kb": bool(row["flagged_for_kb"]),
        "started_at": row["started_at"],
    }


@router.get("/calls")
def list_calls(
    branch_id: str | None = None,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if branch_id and branch_id != "all":
        rows = conn.execute("SELECT * FROM calls WHERE tenant_id = ? AND branch_id = ? ORDER BY started_at DESC", (ctx.tenant_id, branch_id)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM calls WHERE tenant_id = ? ORDER BY started_at DESC", (ctx.tenant_id,)).fetchall()
    return {"items": [_call_dict(r) for r in rows]}


@router.get("/calls/{call_id}")
def get_call(
    call_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM calls WHERE id = ? AND tenant_id = ?", (call_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "CALL_NOT_FOUND", "Call not found.")
    return {"call": _call_dict(row)}


@router.post("/calls/click-to-call", status_code=201)
async def click_to_call(
    body: ClickToCallRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    lead = conn.execute("SELECT * FROM leads WHERE id = ? AND tenant_id = ?", (body.lead_id, ctx.tenant_id)).fetchone()
    if not lead:
        raise ApiError(404, "LEAD_NOT_FOUND", "Lead not found.")
    if lead["opted_out"]:
        raise ApiError(409, "CONTACT_OPTED_OUT", "Automated/outbound outreach blocked: contact opted out (STOP).")

    branch = conn.execute("SELECT * FROM branches WHERE id = ?", (lead["branch_id"],)).fetchone()
    user = conn.execute("SELECT phone FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
    call_id = f"call-{uuid4().hex[:8]}"
    provider_sid = None
    if settings.exotel_sid and settings.exotel_api_key and settings.exotel_api_token and branch and user and user["phone"]:
        try:
            host = request.headers.get("host") or "localhost:8000"
            res = await ExotelClient().initiate_click_to_call(
                from_number=user["phone"],
                to_number=lead["phone"],
                caller_id=branch["phone"],
                status_callback_url=f"https://{host}/hooks/exotel/status?call_id={call_id}",
            )
            provider_sid = (res.get("Call") or {}).get("Sid")
        except Exception:
            provider_sid = None

    conn.execute(
        """
        INSERT INTO calls (id, tenant_id, branch_id, lead_id, provider_conversation_id, caller_name, phone, direction, language, handled_by, status, outcome, summary)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'outbound', ?, ?, 'initiated', 'Bridging to staff phone', ?)
        """,
        (call_id, ctx.tenant_id, lead["branch_id"], lead["id"], provider_sid, lead["name"], lead["phone"], lead["language"], ctx.user_name, f"Click-to-call initiated by {ctx.user_name}."),
    )
    row = conn.execute("SELECT * FROM calls WHERE id = ?", (call_id,)).fetchone()
    return {"call": _call_dict(row)}


@router.post("/calls/{call_id}/flag-kb")
def flag_call_kb(
    call_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM calls WHERE id = ? AND tenant_id = ?", (call_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "CALL_NOT_FOUND", "Call not found.")
    conn.execute("UPDATE calls SET flagged_for_kb = 1 WHERE id = ?", (call_id,))
    return {"ok": True}
