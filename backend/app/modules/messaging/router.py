import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles
from app.integrations.whatsapp.client import dispatch_whatsapp_message
from app.workers.scheduler import record_usage_units

router = APIRouter(tags=["messaging"])


class SendMessageRequest(BaseModel):
    body: str
    automated: bool = False


@router.get("/conversations")
def list_conversations(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    convs = conn.execute("SELECT * FROM conversations WHERE tenant_id = ? ORDER BY last_message_at DESC", (ctx.tenant_id,)).fetchall()
    items = []
    for c in convs:
        msgs = conn.execute("SELECT id, sender, body, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at ASC", (c["id"],)).fetchall()
        items.append(dict(c) | {"opted_out": bool(c["opted_out"]), "messages": [dict(m) for m in msgs]})
    return {"items": items}


@router.post("/conversations/{conv_id}/messages", status_code=201)
async def send_message(
    conv_id: str,
    body: SendMessageRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    conv = conn.execute("SELECT * FROM conversations WHERE id = ? AND tenant_id = ?", (conv_id, ctx.tenant_id)).fetchone()
    if not conv:
        raise ApiError(404, "CONVERSATION_NOT_FOUND", "Conversation not found.")
    if conv["opted_out"]:
        raise ApiError(409, "CONTACT_OPTED_OUT", "Contact opted out (STOP); outbound WhatsApp messages are blocked.")
    if not body.body.strip():
        raise ApiError(422, "EMPTY_MESSAGE", "Message body cannot be empty.")

    msg_id = f"msg-{uuid4().hex[:8]}"
    sender = "ai" if body.automated else "staff"
    clean_body = body.body.strip()
    conn.execute(
        "INSERT INTO messages (id, tenant_id, conversation_id, sender, body) VALUES (?, ?, ?, ?, ?)",
        (msg_id, ctx.tenant_id, conv_id, sender, clean_body),
    )
    dispatch = await dispatch_whatsapp_message(
        conn,
        tenant_id=ctx.tenant_id,
        to_phone_e164=conv["phone"],
        body_text=clean_body,
    )
    record_usage_units(conn, ctx.tenant_id, "whatsapp_messages", 1)
    conn.execute("UPDATE conversations SET last_message_at = datetime('now') WHERE id = ?", (conv_id,))
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (msg_id,)).fetchone()
    return {"message": dict(row), "dispatch": dispatch}


@router.post("/conversations/{conv_id}/takeover")
def takeover_conversation(
    conv_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    conv = conn.execute("SELECT * FROM conversations WHERE id = ? AND tenant_id = ?", (conv_id, ctx.tenant_id)).fetchone()
    if not conv:
        raise ApiError(404, "CONVERSATION_NOT_FOUND", "Conversation not found.")
    conn.execute("UPDATE conversations SET handler = 'staff' WHERE id = ?", (conv_id,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Conversation Takeover", entity="conversation", entity_id=conv_id, ip=request.client.host if request.client else None)
    return {"handler": "staff"}


@router.post("/conversations/{conv_id}/handback")
def handback_conversation(
    conv_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office")),
    conn: sqlite3.Connection = Depends(get_db),
):
    conv = conn.execute("SELECT * FROM conversations WHERE id = ? AND tenant_id = ?", (conv_id, ctx.tenant_id)).fetchone()
    if not conv:
        raise ApiError(404, "CONVERSATION_NOT_FOUND", "Conversation not found.")
    conn.execute("UPDATE conversations SET handler = 'ai' WHERE id = ?", (conv_id,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Conversation Handback to AI", entity="conversation", entity_id=conv_id, ip=request.client.host if request.client else None)
    return {"handler": "ai"}
