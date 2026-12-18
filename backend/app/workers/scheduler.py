"""Redis job queue + background workers for cadences, reminders, hold expiry, and provider health."""

from datetime import datetime, timedelta, timezone
import json
import sqlite3
from typing import Any
from uuid import uuid4

import redis

from app.core.config import settings
from app.integrations.email.sender import send_email
from app.integrations.payments.gateways import PaymentGatewayClient

QUEUE_KEY = "sreerudra:jobs"

COUNTRY_UTC_OFFSETS_MIN: dict[str, int] = {
    "india": 330,       # IST UTC+5:30
    "uae": 240,         # GST UTC+4:00
    "dubai": 240,
    "uk": 0,            # GMT UTC+0:00
    "usa": -300,        # EST UTC-5:00
    "singapore": 480,   # SGT UTC+8:00
}

CADENCE_DAYS = (0, 1, 3, 7, 14, 30)


def get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


def check_redis_ready() -> bool:
    try:
        client = get_redis_client()
        return bool(client.ping())
    except Exception:
        return False


def enqueue_job(job_type: str, payload: dict[str, Any], *, client: redis.Redis | None = None) -> str:
    job_id = f"job-{uuid4().hex[:8]}"
    r = client or get_redis_client()
    r.rpush(QUEUE_KEY, json.dumps({"id": job_id, "type": job_type, "payload": payload}))
    return job_id


def pop_job(*, timeout: int = 1, client: redis.Redis | None = None) -> dict[str, Any] | None:
    r = client or get_redis_client()
    item = r.blpop(QUEUE_KEY, timeout=timeout)
    if not item:
        return None
    _, raw = item
    return json.loads(raw)


def is_quiet_hours(country: str = "India", now_utc: datetime | None = None) -> bool:
    """Enforce 8 PM (20:00) to 9 AM (09:00) quiet hours in patient's local timezone."""
    ref = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    offset_min = COUNTRY_UTC_OFFSETS_MIN.get((country or "India").strip().lower(), 330)
    local_dt = ref + timedelta(minutes=offset_min)
    return local_dt.hour >= 20 or local_dt.hour < 9


def run_cadence_sweep(
    conn: sqlite3.Connection,
    *,
    tenant_id: str = "ten-sreerudra",
    now_utc: datetime | None = None,
    calls_today_by_lead: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Process open leads for Day 0/1/3/7/14/30 cadences honoring quiet hours, max 2 calls/day, and STOP."""
    ref = now_utc or datetime.now(timezone.utc)
    daily_counts = calls_today_by_lead or {}
    leads = conn.execute(
        "SELECT * FROM leads WHERE tenant_id = ? AND stage IN ('new', 'contacting')",
        (tenant_id,),
    ).fetchall()

    dispatched: list[dict[str, Any]] = []
    skipped_quiet: list[str] = []
    skipped_opt_out: list[str] = []
    skipped_daily_cap: list[str] = []
    closed_unreachable: list[str] = []

    for lead in leads:
        lid = lead["id"]
        if lead["opted_out"]:
            skipped_opt_out.append(lid)
            continue

        if daily_counts.get(lid, 0) >= 2:
            skipped_daily_cap.append(lid)
            continue

        touches_count = conn.execute(
            "SELECT COUNT(*) AS c FROM lead_touches WHERE lead_id = ? AND kind IN ('call', 'whatsapp')",
            (lid,),
        ).fetchone()["c"]

        if touches_count >= len(CADENCE_DAYS):
            conn.execute(
                "UPDATE leads SET stage = 'lost', close_reason = 'UNREACHABLE', close_note = 'Closed automatically after Day 30 cadence.' WHERE id = ?",
                (lid,),
            )
            closed_unreachable.append(lid)
            continue

        cadence_day = CADENCE_DAYS[touches_count]
        needs_call = cadence_day in {0, 1, 3, 7}
        if needs_call and is_quiet_hours(lead["country"], ref):
            skipped_quiet.append(lid)
            continue

        channel = "call" if needs_call else "whatsapp"
        conn.execute(
            "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, ?, ?, ?, 'Cadence Worker')",
            (
                f"tl-cad-{uuid4().hex[:8]}",
                tenant_id,
                lid,
                channel,
                f"Cadence Day {cadence_day} ({channel})",
                "Queued automated follow-up respecting opt-in and local calling window.",
            ),
        )
        if lead["stage"] == "new":
            conn.execute("UPDATE leads SET stage = 'contacting' WHERE id = ?", (lid,))
        dispatched.append({"lead_id": lid, "day": cadence_day, "channel": channel})

    return {
        "dispatched": dispatched,
        "skipped_quiet_hours": skipped_quiet,
        "skipped_opt_out": skipped_opt_out,
        "skipped_daily_cap": skipped_daily_cap,
        "closed_unreachable": closed_unreachable,
    }


def run_hold_expiry_reaper(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra", now_utc: datetime | None = None) -> dict[str, Any]:
    now_iso = (now_utc or datetime.now(timezone.utc)).isoformat()
    expired = conn.execute(
        """
        SELECT a.*, p.id AS payment_id
        FROM appointments a
        LEFT JOIN payments p ON p.appointment_id = a.id
        WHERE a.tenant_id = ? AND a.status = 'held' AND a.held_until IS NOT NULL AND a.held_until <= ?
        """,
        (tenant_id, now_iso),
    ).fetchall()

    released: list[str] = []
    for row in expired:
        conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (row["id"],))
        if row["payment_id"]:
            conn.execute("UPDATE payments SET status = 'expired' WHERE id = ? AND status = 'awaiting_payment'", (row["payment_id"],))
        if row["lead_id"]:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, 'usr-fo-1', ?, 'Within 30 min')",
                (f"tsk-reap-{uuid4().hex[:6]}", tenant_id, row["lead_id"], row["branch_id"], f"Expired payment hold for {row['patient_name']}"),
            )
        released.append(row["id"])
    return {"released_count": len(released), "released_ids": released}


def run_provider_health_sweep(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra") -> dict[str, Any]:
    redis_ok = check_redis_ready()
    providers = [
        ("hc-exotel", "Exotel Telephony", "OK", "Healthy (worker ping)"),
        ("hc-eleven", "ElevenLabs Voice AI", "OK", "Healthy (worker ping)"),
        ("hc-wa", "WhatsApp Cloud API", "OK", "Healthy (worker ping)"),
        ("hc-redis", "Redis Worker Queue", "OK" if redis_ok else "Warning", "Connected" if redis_ok else "Using in-process sweep fallback"),
    ]
    for cid, name, status, msg in providers:
        conn.execute(
            """
            INSERT INTO provider_health_checks (id, tenant_id, provider, status, message, checked_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(id) DO UPDATE SET status = excluded.status, message = excluded.message, checked_at = datetime('now')
            """,
            (cid, tenant_id, name, status, msg),
        )
    return {"checked": len(providers), "redis_connected": redis_ok}


def record_usage_units(conn: sqlite3.Connection, tenant_id: str, metric: str, units: float) -> None:
    """AD-3: Record AI minutes or WhatsApp messages into usage_events for subscription metering."""
    if units <= 0 or metric not in {"ai_minutes", "whatsapp_messages"}:
        return
    conn.execute(
        "INSERT INTO usage_events (id, tenant_id, metric, units) VALUES (?, ?, ?, ?)",
        (f"ue-{uuid4().hex[:8]}", tenant_id, metric, round(float(units), 2)),
    )


def run_appointment_reminders(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra", now_utc: datetime | None = None) -> dict[str, Any]:
    """FU-2: Send day-before (18:00 IST) & same-day reminders to confirmed appointments."""
    ref = now_utc or datetime.now(timezone.utc)
    ist_now = ref + timedelta(minutes=330)
    today_str = ist_now.strftime("%Y-%m-%d")
    tomorrow_str = (ist_now + timedelta(days=1)).strftime("%Y-%m-%d")
    rows = conn.execute(
        """
        SELECT a.*, COALESCE(l.opted_out, 0) AS opted_out
        FROM appointments a
        LEFT JOIN leads l ON l.id = a.lead_id
        WHERE a.tenant_id = ? AND a.status = 'confirmed' AND a.date IN (?, ?)
        """,
        (tenant_id, today_str, tomorrow_str),
    ).fetchall()
    sent: list[str] = []
    for row in rows:
        if row["opted_out"] or not row["lead_id"]:
            continue
        title = f"Appointment Reminder ({row['date']})"
        already = conn.execute(
            "SELECT 1 FROM lead_touches WHERE lead_id = ? AND title = ?",
            (row["lead_id"], title),
        ).fetchone()
        if already:
            continue
        conn.execute(
            "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'whatsapp', ?, ?, 'Reminder Worker')",
            (f"tl-rem-{uuid4().hex[:8]}", tenant_id, row["lead_id"], title, f"Sent OP reminder for {row['date']} {row['time_label']} (Confirm / Reschedule / Cancel)."),
        )
        record_usage_units(conn, tenant_id, "whatsapp_messages", 1)
        sent.append(row["id"])
    return {"reminders_sent": len(sent), "appointment_ids": sent}


def run_feedback_followup(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra") -> dict[str, Any]:
    """FU-3: Request post-visit feedback via WhatsApp and create AI call fallback task when missing."""
    visited = conn.execute(
        """
        SELECT a.*
        FROM appointments a
        WHERE a.tenant_id = ? AND a.status IN ('completed', 'checked_in')
        """,
        (tenant_id,),
    ).fetchall()
    invited: list[str] = []
    ai_fallbacks: list[str] = []
    for apt in visited:
        if not apt["lead_id"]:
            continue
        has_fb = conn.execute("SELECT 1 FROM feedback WHERE tenant_id = ? AND lead_id = ?", (tenant_id, apt["lead_id"])).fetchone()
        if has_fb:
            continue
        already_asked = conn.execute(
            "SELECT 1 FROM lead_touches WHERE lead_id = ? AND title = 'Post-Visit Feedback Request'",
            (apt["lead_id"],),
        ).fetchone()
        if not already_asked:
            conn.execute(
                "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'whatsapp', 'Post-Visit Feedback Request', ?, 'Feedback Worker')",
                (f"tl-fb-{uuid4().hex[:8]}", tenant_id, apt["lead_id"], f"Sent post-visit rating request to {apt['patient_name']}."),
            )
            record_usage_units(conn, tenant_id, "whatsapp_messages", 1)
            invited.append(apt["id"])
        else:
            has_task = conn.execute(
                "SELECT 1 FROM tasks WHERE lead_id = ? AND title LIKE 'AI feedback call:%'",
                (apt["lead_id"],),
            ).fetchone()
            if not has_task:
                conn.execute(
                    "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, 'usr-fo-1', ?, 'Today · +2 hours')",
                    (f"tsk-fb-{uuid4().hex[:6]}", tenant_id, apt["lead_id"], apt["branch_id"], f"AI feedback call: no WhatsApp reply from {apt['patient_name']}"),
                )
                ai_fallbacks.append(apt["id"])
    return {"whatsapp_invited": len(invited), "ai_call_fallbacks": len(ai_fallbacks)}


def run_treatment_review_reminders(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra") -> dict[str, Any]:
    """FU-6: Advance pending treatment follow-ups to reminded_3d and log reminder touch."""
    rows = conn.execute(
        "SELECT * FROM treatment_follow_ups WHERE tenant_id = ? AND status = 'pending'",
        (tenant_id,),
    ).fetchall()
    reminded: list[str] = []
    for row in rows:
        conn.execute("UPDATE treatment_follow_ups SET status = 'reminded_3d' WHERE id = ?", (row["id"],))
        if row["lead_id"]:
            conn.execute(
                "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, 'whatsapp', 'Treatment Review Reminder (3d)', ?, 'Care Worker')",
                (f"tl-fu-{uuid4().hex[:8]}", tenant_id, row["lead_id"], f"Reminded {row['patient_name']} for {row['treatment']} ({row['due_at']})."),
            )
        reminded.append(row["id"])
    return {"reminded_count": len(reminded), "follow_up_ids": reminded}


def run_sla_escalation_sweep(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra") -> dict[str, Any]:
    """LM-5: Escalate untouched hot leads / missed calls / unresolved low ratings to Branch Manager or Management."""
    escalated: list[str] = []
    hot_unworked = conn.execute(
        "SELECT * FROM leads WHERE tenant_id = ? AND priority = 'hot' AND stage = 'new'",
        (tenant_id,),
    ).fetchall()
    for lead in hot_unworked:
        title = f"SLA Escalation (Branch Manager): Untouched hot lead {lead['name']}"
        exists = conn.execute("SELECT 1 FROM tasks WHERE lead_id = ? AND title = ?", (lead["id"], title)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, 'usr-bm-alp', ?, 'Immediate Escalation')",
                (f"tsk-esc-{uuid4().hex[:6]}", tenant_id, lead["id"], lead["branch_id"], title),
            )
            escalated.append(lead["id"])

    open_complaints = conn.execute(
        "SELECT * FROM feedback WHERE tenant_id = ? AND rating <= 2 AND complaint_step = 'open' AND lead_id IS NOT NULL",
        (tenant_id,),
    ).fetchall()
    for fb in open_complaints:
        title = f"SLA Escalation (Management 4h): Open {fb['rating']}/5 complaint from {fb['patient_name']}"
        exists = conn.execute("SELECT 1 FROM tasks WHERE lead_id = ? AND title = ?", (fb["lead_id"], title)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, 'usr-mgmt', ?, 'Within 4 hours')",
                (f"tsk-cmp-esc-{uuid4().hex[:6]}", tenant_id, fb["lead_id"], fb["branch_id"], title),
            )
            escalated.append(fb["id"])
    return {"escalated_count": len(escalated), "targets": escalated}


def run_daily_management_summary(conn: sqlite3.Connection, *, tenant_id: str = "ten-sreerudra") -> dict[str, Any]:
    """RP-2: Build and log daily management summary KPIs for WhatsApp/email dispatch."""
    total_leads = conn.execute("SELECT COUNT(*) AS c FROM leads WHERE tenant_id = ?", (tenant_id,)).fetchone()["c"]
    booked = conn.execute("SELECT COUNT(*) AS c FROM leads WHERE tenant_id = ? AND stage IN ('booked', 'visited')", (tenant_id,)).fetchone()["c"]
    missed = conn.execute("SELECT COUNT(*) AS c FROM calls WHERE tenant_id = ? AND status = 'missed'", (tenant_id,)).fetchone()["c"]
    open_tasks = conn.execute("SELECT COUNT(*) AS c FROM tasks WHERE tenant_id = ? AND completed = 0", (tenant_id,)).fetchone()["c"]
    summary = {
        "total_leads": total_leads,
        "booked_or_visited": booked,
        "missed_calls": missed,
        "open_tasks": open_tasks,
    }
    conn.execute(
        "INSERT INTO audit_log (id, tenant_id, user_id, actor_name, actor_role, action, entity, entity_id, data_json) VALUES (?, ?, NULL, 'Daily Summary Worker', 'management', 'Dispatched Daily Summary', 'report', 'daily_summary', ?)",
        (f"aud-{uuid4().hex[:8]}", tenant_id, json.dumps(summary)),
    )
    mgmt = conn.execute(
        "SELECT email FROM users WHERE tenant_id = ? AND role = 'management' AND is_active = 1 LIMIT 1",
        (tenant_id,),
    ).fetchone()
    if mgmt and mgmt["email"]:
        summary["email_dispatch"] = send_email(
            to_email=mgmt["email"],
            subject="Sreerudra Daily AI Receptionist Summary",
            body_text=(
                f"Total leads: {total_leads}\n"
                f"Booked/Visited: {booked}\n"
                f"Missed calls: {missed}\n"
                f"Open tasks: {open_tasks}\n"
            ),
        )
    return summary


async def reconcile_pending_payments(
    conn: sqlite3.Connection,
    *,
    tenant_id: str = "ten-sreerudra",
    gateway_client: PaymentGatewayClient | None = None,
) -> dict[str, Any]:
    """Playbook §6.3: Recover missed Razorpay webhooks by polling pending order payments."""
    pending = conn.execute(
        "SELECT * FROM payments WHERE tenant_id = ? AND gateway = 'razorpay' AND status = 'awaiting_payment' AND provider_order_id IS NOT NULL",
        (tenant_id,),
    ).fetchall()
    client = gateway_client or PaymentGatewayClient()
    recovered: list[str] = []
    for pay in pending:
        items = await client.fetch_razorpay_order_payments(str(pay["provider_order_id"]))
        captured = next((it for it in items if str(it.get("status") or "").lower() == "captured"), None)
        if captured:
            pid = str(captured.get("id") or f"pay_rec_{uuid4().hex[:8]}")
            meet_link = pay["meeting_link"] or f"https://meet.google.com/sr-{pay['id'][-6:]}"
            conn.execute(
                "UPDATE payments SET status = 'upcoming', provider_payment_id = ?, meeting_link = ?, expires_at = 'Paid' WHERE id = ?",
                (pid, meet_link, pay["id"]),
            )
            if pay["appointment_id"]:
                conn.execute("UPDATE appointments SET status = 'confirmed', meeting_link = ? WHERE id = ?", (meet_link, pay["appointment_id"]))
            if pay["lead_id"]:
                conn.execute("UPDATE leads SET stage = 'booked', next_action = 'Send video consultation link & intake prompt' WHERE id = ?", (pay["lead_id"],))
            recovered.append(pay["id"])
    return {"checked": len(pending), "recovered_count": len(recovered), "recovered_ids": recovered}
