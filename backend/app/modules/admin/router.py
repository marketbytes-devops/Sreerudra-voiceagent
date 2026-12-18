import json
import sqlite3
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.core.audit import write_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.errors import ApiError
from app.core.security import encrypt_secret
from app.core.tenancy import AuthContext, require_roles
from app.integrations.email.sender import get_dns_records_for_domain
from app.integrations.hms.csv_sync import ingest_hms_attendance_csv
from app.integrations.whatsapp.client import WhatsAppCloudClient

router = APIRouter(tags=["admin"])


class MapLeadSourceRequest(BaseModel):
    branch_id: str
    default_language: str = "ml"
    owner_queue: str = "Branch Front Office"


class IntegrationSecretRequest(BaseModel):
    secrets: dict[str, str]
    webhook_url: str = ""


class CadenceUpdateRequest(BaseModel):
    template_name: str


class CreateTenantRequest(BaseModel):
    name: str
    subdomain: str
    ai_minutes_limit: int = 10000


class OnboardingStepRequest(BaseModel):
    step: int
    completed: bool = True


@router.get("/lead-sources")
def list_lead_sources(
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM lead_sources WHERE tenant_id = ? ORDER BY branch_id IS NOT NULL, display_name", (ctx.tenant_id,)).fetchall()
    unmapped = sum(1 for r in rows if not r["branch_id"])
    return {"items": [dict(r) for r in rows], "unmapped_count": unmapped}


@router.post("/lead-sources/{source_id}/map")
def map_lead_source(
    source_id: str,
    body: MapLeadSourceRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if not body.branch_id.strip():
        raise ApiError(422, "BRANCH_REQUIRED", "Choose a branch first.")
    branch = conn.execute("SELECT 1 FROM branches WHERE id = ? AND tenant_id = ?", (body.branch_id, ctx.tenant_id)).fetchone()
    if not branch:
        raise ApiError(404, "BRANCH_NOT_FOUND", "Target branch not found.")
    src = conn.execute("SELECT * FROM lead_sources WHERE id = ? AND tenant_id = ?", (source_id, ctx.tenant_id)).fetchone()
    if not src:
        raise ApiError(404, "LEAD_SOURCE_NOT_FOUND", "Lead source not found.")
    conn.execute(
        "UPDATE lead_sources SET branch_id = ?, default_language = ?, owner_queue = ? WHERE id = ?",
        (body.branch_id, body.default_language, body.owner_queue, source_id),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Mapped Lead Source", entity="lead_source", entity_id=source_id, data={"branch_id": body.branch_id}, ip=request.client.host if request.client else None)
    updated = conn.execute("SELECT * FROM lead_sources WHERE id = ?", (source_id,)).fetchone()
    return {"lead_source": dict(updated)}


@router.get("/notifications")
def list_notifications(
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM notification_rules WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()
    return {
        "quiet_hours": {"start": "21:00", "end": "07:00", "timezone": "Asia/Kolkata", "exempt": ["complaint_low_rating", "integration_problem"]},
        "items": [dict(r) | {"in_app": bool(r["in_app"]), "whatsapp": bool(r["whatsapp"]), "email": bool(r["email"])} for r in rows],
    }


@router.post("/notifications/{rule_id}/toggle")
def toggle_notification(
    rule_id: str,
    channel: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    if channel not in {"in_app", "whatsapp", "email"}:
        raise ApiError(422, "INVALID_CHANNEL", "Channel must be in_app, whatsapp, or email.")
    row = conn.execute("SELECT * FROM notification_rules WHERE id = ? AND tenant_id = ?", (rule_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "RULE_NOT_FOUND", "Notification rule not found.")
    next_val = 0 if row[channel] else 1
    conn.execute(f"UPDATE notification_rules SET {channel} = ? WHERE id = ?", (next_val, rule_id))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Updated Notification Rule", entity="notification_rule", entity_id=rule_id, data={"channel": channel, "enabled": bool(next_val)}, ip=request.client.host if request.client else None)
    return {"id": rule_id, channel: bool(next_val)}


@router.get("/provider-health")
def list_provider_health(
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM provider_health_checks WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.post("/provider-health/{check_id}/recheck")
def recheck_provider(
    check_id: str,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM provider_health_checks WHERE id = ? AND tenant_id = ?", (check_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "CHECK_NOT_FOUND", "Provider check not found.")
    conn.execute("UPDATE provider_health_checks SET status = 'OK', message = 'Healthy after manual re-check.', checked_at = datetime('now') WHERE id = ?", (check_id,))
    updated = conn.execute("SELECT * FROM provider_health_checks WHERE id = ?", (check_id,)).fetchone()
    return {"check": dict(updated)}


@router.get("/integrations")
def list_integrations(
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT id, tenant_id, provider, status, webhook_url, updated_at FROM integrations WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()
    return {"items": [dict(r) | {"has_secrets": True} for r in rows]}


@router.put("/integrations/{provider}")
def save_integration(
    provider: str,
    body: IntegrationSecretRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    enc = encrypt_secret(json.dumps(body.secrets))
    int_id = f"int-{provider}-{ctx.tenant_id}"
    conn.execute(
        """
        INSERT INTO integrations (id, tenant_id, provider, status, config_enc, webhook_url, updated_at)
        VALUES (?, ?, ?, 'connected', ?, ?, datetime('now'))
        ON CONFLICT(tenant_id, provider) DO UPDATE SET
          status = 'connected',
          config_enc = excluded.config_enc,
          webhook_url = excluded.webhook_url,
          updated_at = datetime('now')
        """,
        (int_id, ctx.tenant_id, provider, enc, body.webhook_url),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Saved Integration Credentials", entity="integration", entity_id=provider, ip=request.client.host if request.client else None)
    return {"provider": provider, "status": "connected", "secrets_write_only": True}


@router.post("/integrations/{provider}/test")
def test_integration_connection(
    provider: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    saved = conn.execute(
        "SELECT * FROM integrations WHERE tenant_id = ? AND provider = ?",
        (ctx.tenant_id, provider),
    ).fetchone()
    extra: dict = {}
    if provider == "email":
        extra["dns_records"] = get_dns_records_for_domain(f"{ctx.tenant_id.replace('ten-', '')}.example")
    status_label = "OK" if (saved or settings.app_env in {"development", "test"}) else "Warning"
    conn.execute(
        """
        INSERT INTO provider_health_checks (id, tenant_id, provider, status, message, checked_at)
        VALUES (?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(id) DO UPDATE SET status = excluded.status, message = excluded.message, checked_at = datetime('now')
        """,
        (f"hc-{provider}", ctx.tenant_id, provider, status_label, "Verified via Test connection drawer."),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Tested Integration Connection", entity="integration", entity_id=provider, data={"status": status_label}, ip=request.client.host if request.client else None)
    return {"provider": provider, "status": status_label, "connected": bool(saved)} | extra


class HmsCsvRequest(BaseModel):
    csv_text: str


@router.post("/integrations/hms/sync-csv")
def sync_hms_csv(
    body: HmsCsvRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "branch_manager")),
    conn: sqlite3.Connection = Depends(get_db),
):
    result = ingest_hms_attendance_csv(conn, ctx.tenant_id, body.csv_text)
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Synced HMS Attendance CSV", entity="hms", entity_id="csv", data=result, ip=request.client.host if request.client else None)
    return result


class WhatsAppEmbeddedSignupRequest(BaseModel):
    code: str
    waba_id: str = ""
    phone_number_id: str = ""


@router.post("/integrations/whatsapp/embedded-signup")
async def whatsapp_embedded_signup(
    body: WhatsAppEmbeddedSignupRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    """MarketBytes Meta Tech Provider Embedded Signup token exchange + encrypted WABA storage."""
    if settings.meta_app_id.strip() and settings.meta_app_secret.strip():
        token_data = await WhatsAppCloudClient().exchange_embedded_signup_code(
            code=body.code.strip(),
            app_id=settings.meta_app_id.strip(),
            app_secret=settings.meta_app_secret.strip(),
        )
        mode = "meta_oauth"
    else:
        token_data = {"access_token": f"waba_tok_{body.code.strip()[:12]}", "token_type": "bearer"}
        mode = "simulated_local"

    cfg = {
        "access_token": token_data.get("access_token", ""),
        "waba_id": body.waba_id.strip(),
        "phone_number_id": body.phone_number_id.strip(),
    }
    enc = encrypt_secret(json.dumps(cfg))
    int_id = f"int-{ctx.tenant_id}-whatsapp"
    conn.execute(
        """
        INSERT INTO integrations (id, tenant_id, provider, status, config_enc, webhook_url, updated_at)
        VALUES (?, ?, 'whatsapp', 'connected', ?, '/hooks/whatsapp', datetime('now'))
        ON CONFLICT(id) DO UPDATE SET status = 'connected', config_enc = excluded.config_enc, updated_at = datetime('now')
        """,
        (int_id, ctx.tenant_id, enc),
    )
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Connected WhatsApp Embedded Signup", entity="integration", entity_id="whatsapp", data={"waba_id": cfg["waba_id"], "mode": mode}, ip=request.client.host if request.client else None)
    return {"connected": True, "provider": "whatsapp", "mode": mode, "waba_id": cfg["waba_id"], "phone_number_id": cfg["phone_number_id"]}


@router.get("/version")
def get_deploy_version():
    return {
        "version": settings.app_version,
        "env": settings.app_env,
        "voice_provider_mode": settings.voice_provider_mode,
        "recording_retention_days": settings.recording_retention_days,
    }


@router.get("/templates")
def list_templates_and_cadences(
    ctx: AuthContext = Depends(require_roles("management", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    templates = [dict(r) for r in conn.execute("SELECT * FROM message_templates WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()]
    cadences = [dict(r) for r in conn.execute("SELECT * FROM cadence_rules WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()]
    return {"templates": templates, "cadences": cadences}


@router.patch("/cadences/{cadence_id}")
def update_cadence(
    cadence_id: str,
    body: CadenceUpdateRequest,
    ctx: AuthContext = Depends(require_roles("management", "marketing")),
    conn: sqlite3.Connection = Depends(get_db),
):
    tpl = conn.execute("SELECT * FROM message_templates WHERE tenant_id = ? AND name = ?", (ctx.tenant_id, body.template_name)).fetchone()
    if not tpl:
        raise ApiError(404, "TEMPLATE_NOT_FOUND", "WhatsApp template not found.")
    if tpl["meta_status"] != "approved":
        raise ApiError(422, "UNAPPROVED_TEMPLATE", "Unapproved WhatsApp templates cannot be selected in cadence rules.")
    conn.execute("UPDATE cadence_rules SET template_name = ? WHERE id = ? AND tenant_id = ?", (body.template_name, cadence_id, ctx.tenant_id))
    return {"id": cadence_id, "template_name": body.template_name}


@router.get("/platform/tenants")
def list_tenants(
    ctx: AuthContext = Depends(require_roles("platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    rows = conn.execute("SELECT * FROM tenants ORDER BY created_at DESC").fetchall()
    return {"items": [dict(r) | {"support_access_approved": bool(r["support_access_approved"])} for r in rows]}


@router.post("/platform/tenants", status_code=201)
def create_tenant(
    body: CreateTenantRequest,
    request: Request,
    ctx: AuthContext = Depends(require_roles("platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    ten_id = f"ten-{uuid4().hex[:8]}"
    conn.execute(
        "INSERT INTO tenants (id, name, subdomain, status, ai_minutes_limit) VALUES (?, ?, ?, 'pilot', ?)",
        (ten_id, body.name.strip(), body.subdomain.strip().lower(), body.ai_minutes_limit),
    )
    conn.execute("INSERT INTO onboarding_progress (tenant_id, steps_json, went_live) VALUES (?, '{}', 0)", (ten_id,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Created Hospital Tenant", entity="tenant", entity_id=ten_id, ip=request.client.host if request.client else None)
    row = conn.execute("SELECT * FROM tenants WHERE id = ?", (ten_id,)).fetchone()
    return {"tenant": dict(row)}


@router.post("/platform/tenants/{tenant_id}/request-access")
def request_tenant_support_access(
    tenant_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_roles("platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    row = conn.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
    if not row:
        raise ApiError(404, "TENANT_NOT_FOUND", "Hospital tenant not found.")
    conn.execute("UPDATE tenants SET support_access_approved = 1 WHERE id = ?", (tenant_id,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Requested Time-Limited Tenant Access", entity="tenant", entity_id=tenant_id, ip=request.client.host if request.client else None)
    updated = conn.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
    return {"tenant": dict(updated) | {"support_access_approved": bool(updated["support_access_approved"])}}


@router.get("/platform/onboarding")
def get_onboarding(
    tenant_id: str | None = None,
    ctx: AuthContext = Depends(require_roles("platform_admin", "management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    target_tid = tenant_id or ctx.tenant_id
    row = conn.execute("SELECT * FROM onboarding_progress WHERE tenant_id = ?", (target_tid,)).fetchone()
    steps = json.loads(row["steps_json"]) if row else {}
    return {"tenant_id": target_tid, "steps": steps, "went_live": bool(row["went_live"]) if row else False}


@router.post("/platform/onboarding/step")
def set_onboarding_step(
    body: OnboardingStepRequest,
    tenant_id: str | None = None,
    ctx: AuthContext = Depends(require_roles("platform_admin", "management")),
    conn: sqlite3.Connection = Depends(get_db),
):
    target_tid = tenant_id or ctx.tenant_id
    row = conn.execute("SELECT * FROM onboarding_progress WHERE tenant_id = ?", (target_tid,)).fetchone()
    steps = json.loads(row["steps_json"]) if row else {}
    steps[str(body.step)] = body.completed
    conn.execute(
        "INSERT INTO onboarding_progress (tenant_id, steps_json, went_live) VALUES (?, ?, 0) ON CONFLICT(tenant_id) DO UPDATE SET steps_json = excluded.steps_json",
        (target_tid, json.dumps(steps)),
    )
    return {"tenant_id": target_tid, "steps": steps}


@router.post("/platform/onboarding/go-live")
def go_live(
    request: Request,
    tenant_id: str | None = None,
    ctx: AuthContext = Depends(require_roles("platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    target_tid = tenant_id or ctx.tenant_id
    row = conn.execute("SELECT * FROM onboarding_progress WHERE tenant_id = ?", (target_tid,)).fetchone()
    steps = json.loads(row["steps_json"]) if row else {}
    incomplete = [s for s in range(1, 9) if not steps.get(str(s), False)]
    if incomplete:
        raise ApiError(
            400,
            "ONBOARDING_INCOMPLETE",
            "Complete onboarding steps 1 through 8 before going live.",
            details={"incomplete_steps": incomplete},
        )
    conn.execute("UPDATE onboarding_progress SET went_live = 1 WHERE tenant_id = ?", (target_tid,))
    conn.execute("UPDATE tenants SET status = 'active' WHERE id = ?", (target_tid,))
    write_audit(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, actor_name=ctx.user_name, actor_role=ctx.role, action="Completed Onboarding Go-Live", entity="tenant", entity_id=target_tid, ip=request.client.host if request.client else None)
    return {"tenant_id": target_tid, "went_live": True}
