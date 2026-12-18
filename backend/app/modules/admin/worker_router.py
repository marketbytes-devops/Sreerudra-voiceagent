import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.database import get_db
from app.core.pg_repository import check_postgres_ready
from app.core.tenancy import AuthContext, require_roles
from app.workers.scheduler import (
    check_redis_ready,
    enqueue_job,
    reconcile_pending_payments,
    run_appointment_reminders,
    run_cadence_sweep,
    run_daily_management_summary,
    run_feedback_followup,
    run_hold_expiry_reaper,
    run_provider_health_sweep,
    run_sla_escalation_sweep,
    run_treatment_review_reminders,
)

router = APIRouter(tags=["workers"])


class SweepRequest(BaseModel):
    enqueue_redis: bool = False


@router.get("/workers/status")
def get_worker_status(
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    checks = [dict(r) for r in conn.execute("SELECT * FROM provider_health_checks WHERE tenant_id = ?", (ctx.tenant_id,)).fetchall()]
    return {
        "postgres_ready": check_postgres_ready(),
        "redis_ready": check_redis_ready(),
        "health_checks": checks,
    }


@router.post("/workers/run-sweep")
async def trigger_worker_sweep(
    body: SweepRequest | None = None,
    ctx: AuthContext = Depends(require_roles("management", "platform_admin")),
    conn: sqlite3.Connection = Depends(get_db),
):
    redis_ok = check_redis_ready()
    job_id = None
    if body and body.enqueue_redis and redis_ok:
        job_id = enqueue_job("all", {"tenant_id": ctx.tenant_id})

    cadence = run_cadence_sweep(conn, tenant_id=ctx.tenant_id)
    reminders = run_appointment_reminders(conn, tenant_id=ctx.tenant_id)
    treatment_reviews = run_treatment_review_reminders(conn, tenant_id=ctx.tenant_id)
    feedback_followup = run_feedback_followup(conn, tenant_id=ctx.tenant_id)
    escalations = run_sla_escalation_sweep(conn, tenant_id=ctx.tenant_id)
    reaper = run_hold_expiry_reaper(conn, tenant_id=ctx.tenant_id)
    payment_reconcile = await reconcile_pending_payments(conn, tenant_id=ctx.tenant_id)
    health = run_provider_health_sweep(conn, tenant_id=ctx.tenant_id)
    daily_summary = run_daily_management_summary(conn, tenant_id=ctx.tenant_id)
    return {
        "redis_job_id": job_id,
        "cadence": cadence,
        "reminders": reminders,
        "treatment_reviews": treatment_reviews,
        "feedback_followup": feedback_followup,
        "escalations": escalations,
        "hold_reaper": reaper,
        "payment_reconcile": payment_reconcile,
        "health": health,
        "daily_summary": daily_summary,
    }
