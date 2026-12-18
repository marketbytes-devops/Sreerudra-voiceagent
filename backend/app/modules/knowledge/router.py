import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, get_current_user, require_roles
from app.integrations.elevenlabs.prompts import (
    DEFAULT_FIRST_MESSAGE,
    V1_ELEVENLABS_CONFIG,
    build_conversation_initiation_payload,
    build_receptionist_system_prompt,
)

router = APIRouter(tags=["knowledge"])


class CreateKbRequest(BaseModel):
    title: str
    category: str = "General"
    branch_scope: str = "All branches"
    language: str = "both"
    content: str


class UpdateAgentConfigRequest(BaseModel):
    greeting_ml: str
    greeting_en: str
    tone: str
    emergency_script: str


@router.get("/kb")
def list_kb(ctx: AuthContext = Depends(get_current_user), conn: sqlite3.Connection = Depends(get_db)):
    rows = conn.execute("SELECT * FROM kb_entries WHERE tenant_id = ? ORDER BY updated_at DESC", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/kb", status_code=201)
def create_kb(
    body: CreateKbRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    kb_id = f"kb-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO kb_entries (id, tenant_id, title, category, branch_scope, language, content, status) VALUES (?, ?, ?, ?, ?, ?, ?, 'draft')",
        (kb_id, ctx.tenant_id, body.title.strip(), body.category, body.branch_scope, body.language, body.content.strip()),
    )
    row = conn.execute("SELECT * FROM kb_entries WHERE id = ?", (kb_id,)).fetchone()
    return {"item": dict(row)}


@router.post("/kb/{kb_id}/submit")
def submit_kb(
    kb_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "doctor", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM kb_entries WHERE id = ? AND tenant_id = ?", (kb_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "KB_NOT_FOUND", "Knowledge entry not found.")
    conn.execute("UPDATE kb_entries SET status = 'in_review', updated_at = datetime('now') WHERE id = ?", (kb_id,))
    return {"status": "in_review"}


@router.post("/kb/{kb_id}/approve")
def approve_kb(
    kb_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM kb_entries WHERE id = ? AND tenant_id = ?", (kb_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "KB_NOT_FOUND", "Knowledge entry not found.")
    conn.execute("UPDATE kb_entries SET status = 'approved', updated_at = datetime('now') WHERE id = ?", (kb_id,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Approved KB Entry", entity="kb", entity_id=kb_id, ip=request.client.host if request.client else None)
    return {"status": "approved"}


@router.post("/kb/{kb_id}/publish")
def publish_kb(
    kb_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM kb_entries WHERE id = ? AND tenant_id = ?", (kb_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "KB_NOT_FOUND", "Knowledge entry not found.")
    conn.execute("UPDATE kb_entries SET status = 'published', updated_at = datetime('now') WHERE id = ?", (kb_id,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Published KB Entry", entity="kb", entity_id=kb_id, ip=request.client.host if request.client else None)
    return {"status": "published"}


@router.get("/branches/{branch_id}/agent-config")
def get_agent_config(
    branch_id: str,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM branch_agent_configs WHERE branch_id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "AGENT_CONFIG_NOT_FOUND", "Branch agent configuration not found.")
    branch = conn.execute("SELECT * FROM branches WHERE id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    kb_rows = conn.execute("SELECT title, content FROM kb_entries WHERE tenant_id = ? AND status = 'published'", (ctx.tenant_id,)).fetchall()
    kb_text = "\n".join(f"- {k['title']}: {k['content']}" for k in kb_rows)
    prompt = build_receptionist_system_prompt(
        clinic_name=f"Sreerudra Ayurveda — {branch['name']}" if branch else "Sreerudra Ayurveda",
        knowledge_base=kb_text,
        clinic_id=branch_id,
        branch_status=branch["status"] if branch else "open",
        opens_on=branch["opens_on"] if branch else None,
    )
    return {
        "config": dict(row),
        "first_message": DEFAULT_FIRST_MESSAGE,
        "initiation_payload": build_conversation_initiation_payload(),
        "elevenlabs_config": V1_ELEVENLABS_CONFIG,
        "compiled_system_prompt": prompt,
    }


@router.put("/branches/{branch_id}/agent-config")
def update_agent_config(
    branch_id: str,
    body: UpdateAgentConfigRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    branch = conn.execute("SELECT 1 FROM branches WHERE id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Branch not found.")
    conn.execute(
        """
        INSERT INTO branch_agent_configs (branch_id, tenant_id, greeting_ml, greeting_en, tone, emergency_script, status)
        VALUES (?, ?, ?, ?, ?, ?, 'draft')
        ON CONFLICT(branch_id) DO UPDATE SET
          greeting_ml = excluded.greeting_ml,
          greeting_en = excluded.greeting_en,
          tone = excluded.tone,
          emergency_script = excluded.emergency_script,
          status = 'draft'
        """,
        (branch_id, ctx.tenant_id, body.greeting_ml, body.greeting_en, body.tone, body.emergency_script),
    )
    row = conn.execute("SELECT * FROM branch_agent_configs WHERE branch_id = ?", (branch_id,)).fetchone()
    return {"config": dict(row)}


@router.post("/branches/{branch_id}/agent-config/publish")
def publish_agent_config(
    branch_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM branch_agent_configs WHERE branch_id = ? AND tenant_id = ?", (branch_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "AGENT_CONFIG_NOT_FOUND", "No agent config saved for this branch.")
    conn.execute(
        "UPDATE branch_agent_configs SET status = 'published', last_published_at = datetime('now') WHERE branch_id = ?",
        (branch_id,),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Published Agent Config", entity="branch_agent_config", entity_id=branch_id, ip=request.client.host if request.client else None)
    updated = conn.execute("SELECT * FROM branch_agent_configs WHERE branch_id = ?", (branch_id,)).fetchone()
    return {"config": dict(updated)}
