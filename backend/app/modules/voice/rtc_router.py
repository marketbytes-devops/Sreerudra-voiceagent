"""Authenticated Browser Voice RTC endpoints (ElevenLabs signed URL + Asha agent sync)."""

import sqlite3
from typing import Callable

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles
from app.integrations.elevenlabs.live_provider import ElevenLabsVoiceProvider
from app.integrations.elevenlabs.prompts import DEFAULT_FIRST_MESSAGE, get_ist_time_greeting

router = APIRouter(tags=["ai-rtc"])


def get_elevenlabs_rtc_client() -> ElevenLabsVoiceProvider:
    if not settings.elevenlabs_api_key.strip():
        raise ApiError(
            400,
            "ELEVENLABS_NOT_CONFIGURED",
            "Add ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID to backend/.env (or run Sync Asha Agent) before starting a live browser voice test.",
        )
    return ElevenLabsVoiceProvider(settings.elevenlabs_api_key.strip())


class SyncAgentRequest(BaseModel):
    branch_id: str = "br-alappuzha"
    agent_id: str | None = None
    voice_id: str | None = None
    public_base_url: str | None = None
    agent_secret: str | None = None


@router.get("/ai/signed-url")
async def get_ai_signed_url(
    branch_id: str = "br-alappuzha",
    voice_id: str | None = None,
    agent_id: str | None = None,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "front_office", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
    client: ElevenLabsVoiceProvider = Depends(get_elevenlabs_rtc_client),
):
    resolved_agent_id = (agent_id or settings.elevenlabs_agent_id).strip()
    if not resolved_agent_id:
        raise ApiError(
            400,
            "ELEVENLABS_NOT_CONFIGURED",
            "ELEVENLABS_AGENT_ID is not set in backend/.env. Click 'Sync Asha Agent to ElevenLabs' first or paste your agent ID.",
        )

    voice_row = None
    if voice_id:
        voice_row = conn.execute(
            "SELECT * FROM voice_profiles WHERE id = ? AND tenant_id = ?",
            (voice_id, ctx.tenant_id),
        ).fetchone()
    if not voice_row:
        voice_row = conn.execute(
            "SELECT * FROM voice_profiles WHERE tenant_id = ? AND status = 'active' ORDER BY created_at DESC LIMIT 1",
            (ctx.tenant_id,),
        ).fetchone()

    signed_url = await client.get_signed_conversation_url(resolved_agent_id)
    return {
        "signed_url": signed_url,
        "agent_id": resolved_agent_id,
        "branch_id": branch_id,
        "active_voice_name": voice_row["name"] if voice_row else "Asha (ElevenLabs Default)",
        "provider_voice_id": voice_row["provider_voice_id"] if voice_row else settings.elevenlabs_voice_id,
        "first_message_template": DEFAULT_FIRST_MESSAGE,
        "dynamic_variables": get_ist_time_greeting(),
    }


@router.post("/ai/sync-agent")
async def sync_elevenlabs_agent(
    body: SyncAgentRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
    client: ElevenLabsVoiceProvider = Depends(get_elevenlabs_rtc_client),
):
    tenant = conn.execute("SELECT name FROM tenants WHERE id = ?", (ctx.tenant_id,)).fetchone()
    clinic_name = tenant["name"] if tenant else "Sreerudra Ayurveda Hospital"

    kb_rows = conn.execute(
        "SELECT title, category, branch_scope, content FROM kb_entries WHERE tenant_id = ? AND status = 'published' ORDER BY category ASC, title ASC",
        (ctx.tenant_id,),
    ).fetchall()
    doc_rows = conn.execute(
        "SELECT d.name, d.specialty, d.fee_inr, b.name AS branch_name FROM doctors d JOIN branches b ON b.id = d.branch_id WHERE d.tenant_id = ? AND d.is_active = 1 AND d.fee_inr > 0 ORDER BY b.name, d.name",
        (ctx.tenant_id,),
    ).fetchall()
    doctor_dir = "\n".join(
        f"- {d['name']} ({d['branch_name']} · Fee ₹{d['fee_inr']}): {d['specialty']}"
        for d in doc_rows
    )
    kb_text = "\n\n".join(
        f"[{r['category']} · {r['branch_scope']}] {r['title']}: {r['content']}"
        for r in kb_rows
    ) or "Sreerudra Ayurveda Multispeciality Hospital — Alappuzha (HQ), Thiruvananthapuram, Kochi (opening soon)."
    if doctor_dir:
        kb_text = f"Active Doctor Directory:\n{doctor_dir}\n\n{kb_text}"

    target_agent_id = (body.agent_id or settings.elevenlabs_agent_id or "").strip() or None
    target_voice_id = (body.voice_id or settings.elevenlabs_voice_id or "").strip() or None

    res = await client.create_or_update_agent(
        clinic_name=clinic_name,
        knowledge_base=kb_text,
        clinic_id=body.branch_id,
        agent_id=target_agent_id,
        voice_id=target_voice_id,
        public_base_url=body.public_base_url,
        agent_secret=body.agent_secret,
    )
    write_audit(
        conn,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        actor_name=ctx.user_name,
        actor_role=ctx.role,
        action="Synced ElevenLabs Asha Agent",
        entity="ai_agent",
        entity_id=str(res.get("agent_id") or ""),
        data={"action": res.get("action"), "tools_registered": len(res.get("tool_ids") or [])},
        ip=request.client.host if request.client else None,
    )
    return res
