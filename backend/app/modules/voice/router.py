import json
import sqlite3
from datetime import date
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.tenancy import AuthContext, require_roles
from app.integrations.elevenlabs.live_provider import get_voice_provider

router = APIRouter(tags=["voice"])


class UploadVoiceRequest(BaseModel):
    name: str
    owner_name: str
    owner_contact: str = ""
    consent_proof: str = ""
    consent_signed: bool = False


class ActivateVoiceRequest(BaseModel):
    branch_ids: list[str]


class VoiceSettingsRequest(BaseModel):
    stability: float = 0.90
    similarity: float = 0.85
    speed: float = 1.0


def _serialize_voice(row: sqlite3.Row) -> dict:
    return dict(row) | {"branch_ids": json.loads(row["branch_ids_json"] or "[]")}


@router.get("/voices")
def list_voices(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager", "doctor")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM voice_profiles WHERE tenant_id = ? ORDER BY type ASC, created_at DESC", (ctx.tenant_id,)).fetchall()
    return {"items": [_serialize_voice(r) for r in rows]}


@router.post("/voices", status_code=201)
async def upload_voice(
    body: UploadVoiceRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not body.consent_signed or not body.consent_proof.strip():
        raise ApiError(422, "CONSENT_REQUIRED", "Voice cloning requires signed consent proof and confirmation checkbox.")

    meta = await get_voice_provider().create_voice(body.name.strip(), b"local-sample", f"{body.name.strip()}.wav")
    voice_id = f"vc-{uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO voice_profiles (id, tenant_id, name, owner_name, owner_contact, provider_voice_id, type, status, consent_proof, consent_date, branch_ids_json)
        VALUES (?, ?, ?, ?, ?, ?, 'cloned', 'ready', ?, ?, '[]')
        """,
        (voice_id, ctx.tenant_id, body.name.strip(), body.owner_name.strip(), body.owner_contact.strip(), meta["provider_voice_id"], body.consent_proof.strip(), date.today().isoformat()),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Uploaded Voice Profile", entity="voice_profile", entity_id=voice_id, data={"owner": body.owner_name}, ip=request.client.host if request.client else None)
    row = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (voice_id,)).fetchone()
    return {"voice": _serialize_voice(row)}


@router.post("/voices/upload", status_code=201)
async def upload_voice_multipart(
    request: Request,
    name: str = Form(...),
    owner_name: str = Form(...),
    owner_contact: str = Form(default=""),
    consent_proof: str = Form(default=""),
    consent_signed: bool = Form(default=False),
    sample_file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not consent_signed or not consent_proof.strip():
        raise ApiError(422, "CONSENT_REQUIRED", "Voice cloning requires signed consent proof and confirmation checkbox.")
    sample_bytes = await sample_file.read()
    if len(sample_bytes) < 16:
        raise ApiError(422, "AUDIO_REQUIRED", "Upload a valid audio recording sample.")
    meta = await get_voice_provider().create_voice(name.strip(), sample_bytes, sample_file.filename or f"{name.strip()}.mp3")
    voice_id = f"vc-{uuid4().hex[:8]}"
    conn.execute(
        """
        INSERT INTO voice_profiles (id, tenant_id, name, owner_name, owner_contact, provider_voice_id, type, status, consent_proof, consent_date, branch_ids_json)
        VALUES (?, ?, ?, ?, ?, ?, 'cloned', 'ready', ?, ?, '[]')
        """,
        (voice_id, ctx.tenant_id, name.strip(), owner_name.strip(), owner_contact.strip(), meta["provider_voice_id"], consent_proof.strip(), date.today().isoformat()),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Uploaded Voice Profile (Audio)", entity="voice_profile", entity_id=voice_id, data={"owner": owner_name, "bytes": len(sample_bytes)}, ip=request.client.host if request.client else None)
    row = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (voice_id,)).fetchone()
    return {"voice": _serialize_voice(row)}


@router.post("/voices/{voice_id}/activate")
async def activate_voice(
    voice_id: str,
    body: ActivateVoiceRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM voice_profiles WHERE id = ? AND tenant_id = ?", (voice_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "VOICE_NOT_FOUND", "Voice profile not found.")
    if row["status"] == "revoked":
        raise ApiError(409, "VOICE_REVOKED", "Revoked voice cannot be activated.")

    await get_voice_provider().set_agent_voice(",".join(body.branch_ids), row["provider_voice_id"])
    conn.execute("UPDATE voice_profiles SET status = 'active', branch_ids_json = ? WHERE id = ?", (json.dumps(body.branch_ids), voice_id))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Activated Voice", entity="voice_profile", entity_id=voice_id, data={"branch_ids": body.branch_ids}, ip=request.client.host if request.client else None)
    updated = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (voice_id,)).fetchone()
    return {"voice": _serialize_voice(updated)}


@router.patch("/voices/{voice_id}/settings")
def update_voice_settings(
    voice_id: str,
    body: VoiceSettingsRequest,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM voice_profiles WHERE id = ? AND tenant_id = ?", (voice_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "VOICE_NOT_FOUND", "Voice profile not found.")
    conn.execute("UPDATE voice_profiles SET stability = ?, similarity = ?, speed = ? WHERE id = ?", (body.stability, body.similarity, body.speed, voice_id))
    updated = conn.execute("SELECT * FROM voice_profiles WHERE id = ?", (voice_id,)).fetchone()
    return {"voice": _serialize_voice(updated)}


@router.post("/branches/{branch_id}/voice/reset")
def reset_branch_voice(
    branch_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    voices = conn.execute("SELECT * FROM voice_profiles WHERE tenant_id = ? AND type = 'cloned'", (ctx.tenant_id,)).fetchall()
    for v in voices:
        bids = [b for b in json.loads(v["branch_ids_json"] or "[]") if b != branch_id]
        conn.execute("UPDATE voice_profiles SET branch_ids_json = ?, status = CASE WHEN ? = '[]' THEN 'ready' ELSE status END WHERE id = ?", (json.dumps(bids), json.dumps(bids), v["id"]))
    lib = conn.execute("SELECT * FROM voice_profiles WHERE tenant_id = ? AND type = 'library' LIMIT 1", (ctx.tenant_id,)).fetchone()
    if lib:
        bids = list(set(json.loads(lib["branch_ids_json"] or "[]") + [branch_id]))
        conn.execute("UPDATE voice_profiles SET status = 'active', branch_ids_json = ? WHERE id = ?", (json.dumps(bids), lib["id"]))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Reset Branch Voice to Library Fallback", entity="branch", entity_id=branch_id, ip=request.client.host if request.client else None)
    return {"ok": True, "fallback_voice_id": lib["id"] if lib else None}


@router.post("/voices/{voice_id}/revoke")
async def revoke_voice(
    voice_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM voice_profiles WHERE id = ? AND tenant_id = ?", (voice_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "VOICE_NOT_FOUND", "Voice profile not found.")
    affected_branches = json.loads(row["branch_ids_json"] or "[]")
    await get_voice_provider().delete_voice(row["provider_voice_id"])
    conn.execute("UPDATE voice_profiles SET status = 'revoked', branch_ids_json = '[]' WHERE id = ?", (voice_id,))

    lib = conn.execute("SELECT * FROM voice_profiles WHERE tenant_id = ? AND type = 'library' LIMIT 1", (ctx.tenant_id,)).fetchone()
    if lib and affected_branches:
        new_bids = sorted(set(json.loads(lib["branch_ids_json"] or "[]") + affected_branches))
        conn.execute("UPDATE voice_profiles SET status = 'active', branch_ids_json = ? WHERE id = ?", (json.dumps(new_bids), lib["id"]))

    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Revoked Voice Consent", entity="voice_profile", entity_id=voice_id, data={"fallback_branches": affected_branches}, ip=request.client.host if request.client else None)
    return {"status": "revoked", "fallback_voice_id": lib["id"] if lib else None, "fallback_branches": affected_branches}
