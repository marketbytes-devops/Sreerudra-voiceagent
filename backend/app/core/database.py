from pathlib import Path
import re
import sqlite3
from typing import Generator

from app.core.config import settings
from app.core.db_adapter import PgCompatConnection
from app.core.security import encrypt_secret, hash_password


def normalize_phone_e164(raw: str) -> str:
    digits = re.sub(r"\D+", "", raw or "")
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 11 and digits.startswith("0"):
        return f"+91{digits[1:]}"
    if digits.startswith("91") and len(digits) == 12:
        return f"+{digits}"
    if raw.strip().startswith("+") and digits:
        return f"+{digits}"
    return f"+{digits}" if digits else ""


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    subdomain TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pilot',
    ai_minutes_limit INTEGER NOT NULL DEFAULT 10000,
    support_access_approved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS branches (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    code TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'opening_soon', 'closed')),
    opens_on TEXT,
    hours_label TEXT NOT NULL DEFAULT '08:00 - 20:00 IST',
    phone TEXT NOT NULL DEFAULT '',
    front_desk_phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    emergency_phone TEXT NOT NULL DEFAULT '+91 90379 03333',
    ai_paused INTEGER NOT NULL DEFAULT 0,
    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, code)
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL CHECK (role IN ('management', 'branch_manager', 'front_office', 'doctor', 'marketing', 'platform_admin')),
    designation TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    mfa_enabled INTEGER NOT NULL DEFAULT 0,
    mfa_secret_enc TEXT NOT NULL DEFAULT '',
    on_duty INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    branch_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, email)
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    phone_e164 TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    local_time_label TEXT NOT NULL DEFAULT 'IST',
    language TEXT NOT NULL DEFAULT 'ml' CHECK (language IN ('ml', 'en')),
    opted_out INTEGER NOT NULL DEFAULT 0,
    consent_whatsapp INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, phone_e164)
);

CREATE TABLE IF NOT EXISTS patients (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    contact_id TEXT NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    relation TEXT NOT NULL DEFAULT 'Self',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS leads (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    contact_id TEXT REFERENCES contacts(id),
    patient_id TEXT REFERENCES patients(id),
    lead_no INTEGER NOT NULL,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'ml' CHECK (language IN ('ml', 'en')),
    country TEXT NOT NULL DEFAULT 'India',
    local_time_label TEXT NOT NULL DEFAULT 'IST',
    source TEXT NOT NULL,
    source_detail TEXT NOT NULL DEFAULT '',
    concern TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT 'new' CHECK (stage IN ('new', 'reached', 'contacting', 'qualified', 'booked', 'visited', 'follow_up', 'nurture', 'won', 'lost')),
    priority TEXT NOT NULL DEFAULT 'warm' CHECK (priority IN ('hot', 'warm', 'cold')),
    owner_id TEXT REFERENCES users(id),
    next_action TEXT,
    next_action_due TEXT,
    close_reason TEXT,
    close_note TEXT,
    opted_out INTEGER NOT NULL DEFAULT 0,
    consent_whatsapp INTEGER NOT NULL DEFAULT 1,
    ai_summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (stage = 'lost' OR (owner_id IS NOT NULL AND next_action IS NOT NULL AND length(trim(next_action)) > 0)),
    CHECK (stage <> 'lost' OR (close_reason IS NOT NULL AND length(trim(close_reason)) > 0)),
    CHECK (close_reason <> 'OTHER' OR (close_note IS NOT NULL AND length(trim(close_note)) > 0))
);

CREATE UNIQUE INDEX IF NOT EXISTS one_open_lead
ON leads (tenant_id, contact_id, patient_id)
WHERE stage NOT IN ('visited', 'lost') AND contact_id IS NOT NULL AND patient_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS lead_touches (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    kind TEXT NOT NULL DEFAULT 'system',
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT 'System',
    call_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    owner_id TEXT NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    due_at TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0,
    outcome TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS doctors (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    name TEXT NOT NULL,
    qualifications TEXT NOT NULL DEFAULT '',
    specialty TEXT NOT NULL DEFAULT 'General Ayurveda',
    fee_inr INTEGER NOT NULL DEFAULT 500,
    fee_usd INTEGER NOT NULL DEFAULT 15,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS doctor_schedules (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    doctor_id TEXT NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    slot_minutes INTEGER NOT NULL DEFAULT 30,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS doctor_leaves (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    doctor_id TEXT NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    doctor_id TEXT NOT NULL REFERENCES doctors(id),
    lead_id TEXT REFERENCES leads(id),
    patient_name TEXT NOT NULL,
    patient_age TEXT,
    date TEXT NOT NULL,
    time_label TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'in_person' CHECK (mode IN ('in_person', 'online')),
    status TEXT NOT NULL DEFAULT 'held' CHECK (status IN ('held', 'confirmed', 'checked_in', 'completed', 'no_show', 'cancelled')),
    confirmation_code TEXT,
    held_until TEXT,
    fee_amount INTEGER NOT NULL DEFAULT 500,
    fee_currency TEXT NOT NULL DEFAULT 'INR',
    meeting_link TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uniq_active_slot
ON appointments (tenant_id, doctor_id, date, time_label)
WHERE status IN ('held', 'confirmed', 'checked_in');

CREATE TABLE IF NOT EXISTS kb_entries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    branch_scope TEXT NOT NULL DEFAULT 'All branches',
    language TEXT NOT NULL DEFAULT 'both',
    content TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'in_review', 'approved', 'published', 'archived')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS branch_agent_configs (
    branch_id TEXT PRIMARY KEY REFERENCES branches(id) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    greeting_ml TEXT NOT NULL DEFAULT '',
    greeting_en TEXT NOT NULL DEFAULT '',
    tone TEXT NOT NULL DEFAULT 'Warm, formal Malayalam (താങ്കൾ)',
    emergency_script TEXT NOT NULL DEFAULT 'Please call 108 or 112 immediately for medical emergencies.',
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'published')),
    last_published_at TEXT
);

CREATE TABLE IF NOT EXISTS branch_routing_rules (
    branch_id TEXT PRIMARY KEY REFERENCES branches(id) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    windows_json TEXT NOT NULL DEFAULT '[]',
    max_attempts_per_day INTEGER NOT NULL DEFAULT 2,
    quiet_start TEXT NOT NULL DEFAULT '20:00',
    quiet_end TEXT NOT NULL DEFAULT '09:00'
);

CREATE TABLE IF NOT EXISTS calls (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    lead_id TEXT REFERENCES leads(id),
    provider_conversation_id TEXT,
    caller_name TEXT NOT NULL DEFAULT 'Unknown Caller',
    phone TEXT NOT NULL,
    direction TEXT NOT NULL DEFAULT 'inbound',
    language TEXT NOT NULL DEFAULT 'ml',
    handled_by TEXT NOT NULL DEFAULT 'AI Receptionist',
    status TEXT NOT NULL DEFAULT 'completed',
    outcome TEXT NOT NULL DEFAULT '',
    duration_sec INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    sentiment TEXT NOT NULL DEFAULT 'neutral',
    recording_url TEXT,
    transcript_json TEXT NOT NULL DEFAULT '[]',
    ai_actions_json TEXT NOT NULL DEFAULT '[]',
    unanswered_question TEXT,
    flagged_for_kb INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS escalation_tickets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    ticket_code TEXT NOT NULL,
    patient_name TEXT NOT NULL DEFAULT 'Caller',
    patient_phone TEXT NOT NULL DEFAULT 'Unknown',
    reason TEXT NOT NULL DEFAULT '',
    urgency TEXT NOT NULL DEFAULT 'normal' CHECK (urgency IN ('normal', 'emergency')),
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uniq_call_provider_conv
ON calls (tenant_id, provider_conversation_id)
WHERE provider_conversation_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    lead_id TEXT REFERENCES leads(id),
    contact_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    handler TEXT NOT NULL DEFAULT 'ai' CHECK (handler IN ('ai', 'staff')),
    opted_out INTEGER NOT NULL DEFAULT 0,
    last_message_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender TEXT NOT NULL CHECK (sender IN ('patient', 'ai', 'staff')),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS admissions (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    lead_id TEXT REFERENCES leads(id),
    patient_name TEXT NOT NULL,
    treatment TEXT NOT NULL,
    stage TEXT NOT NULL DEFAULT 'enquiry' CHECK (stage IN ('enquiry', 'doctor_review', 'estimate_shared', 'date_fixed', 'admitted', 'dropped')),
    estimate_inr INTEGER NOT NULL DEFAULT 0,
    drop_reason TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS treatment_follow_ups (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    lead_id TEXT REFERENCES leads(id),
    patient_name TEXT NOT NULL,
    treatment TEXT NOT NULL,
    day_label TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    due_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    lead_id TEXT REFERENCES leads(id),
    patient_name TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL DEFAULT '',
    complaint_step TEXT NOT NULL DEFAULT 'open' CHECK (complaint_step IN ('open', 'acknowledged', 'patient_contacted', 'resolved')),
    promos_paused INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS voice_profiles (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    owner_name TEXT NOT NULL,
    owner_contact TEXT NOT NULL DEFAULT '',
    provider_voice_id TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'cloned' CHECK (type IN ('cloned', 'library')),
    status TEXT NOT NULL DEFAULT 'ready' CHECK (status IN ('ready', 'active', 'disabled', 'revoked')),
    consent_proof TEXT NOT NULL DEFAULT '',
    consent_date TEXT NOT NULL DEFAULT '',
    stability REAL NOT NULL DEFAULT 0.90,
    similarity REAL NOT NULL DEFAULT 0.85,
    speed REAL NOT NULL DEFAULT 1.0,
    branch_ids_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS lead_sources (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    external_key TEXT NOT NULL,
    display_name TEXT NOT NULL,
    branch_id TEXT REFERENCES branches(id),
    default_language TEXT NOT NULL DEFAULT 'ml',
    owner_queue TEXT NOT NULL DEFAULT 'Head Office Queue',
    leads_this_month INTEGER NOT NULL DEFAULT 0,
    UNIQUE (tenant_id, kind, external_key)
);

CREATE TABLE IF NOT EXISTS notification_rules (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    event TEXT NOT NULL,
    in_app INTEGER NOT NULL DEFAULT 1,
    whatsapp INTEGER NOT NULL DEFAULT 0,
    email INTEGER NOT NULL DEFAULT 0,
    recipients TEXT NOT NULL DEFAULT 'Management, Branch Manager'
);

CREATE TABLE IF NOT EXISTS provider_health_checks (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OK',
    message TEXT NOT NULL DEFAULT 'Connected',
    checked_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS integrations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_connected',
    config_enc TEXT NOT NULL DEFAULT '',
    webhook_url TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, provider)
);

CREATE TABLE IF NOT EXISTS web_api_keys (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT REFERENCES branches(id),
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS message_templates (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'UTILITY',
    meta_status TEXT NOT NULL DEFAULT 'approved' CHECK (meta_status IN ('approved', 'pending', 'rejected')),
    body_en TEXT NOT NULL,
    body_ml TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cadence_rules (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    stage TEXT NOT NULL,
    day_label TEXT NOT NULL,
    channel TEXT NOT NULL,
    template_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS onboarding_progress (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    steps_json TEXT NOT NULL DEFAULT '{}',
    went_live INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS agent_credentials (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    secret_hash TEXT NOT NULL UNIQUE,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS call_sessions (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id) ON DELETE CASCADE,
    caller_phone TEXT NOT NULL,
    provider_conversation_id TEXT UNIQUE,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    branch_id TEXT NOT NULL REFERENCES branches(id),
    appointment_id TEXT REFERENCES appointments(id),
    lead_id TEXT REFERENCES leads(id),
    doctor_id TEXT REFERENCES doctors(id),
    doctor_name TEXT NOT NULL DEFAULT '',
    patient_name TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    time_ist TEXT NOT NULL DEFAULT '',
    time_local TEXT NOT NULL DEFAULT '',
    gateway TEXT NOT NULL CHECK (gateway IN ('razorpay', 'paypal', 'offline')),
    provider_order_id TEXT,
    provider_payment_id TEXT,
    payment_link TEXT NOT NULL DEFAULT '',
    amount REAL NOT NULL DEFAULT 500.0,
    currency TEXT NOT NULL DEFAULT 'INR',
    status TEXT NOT NULL DEFAULT 'awaiting_payment' CHECK (status IN ('awaiting_payment', 'upcoming', 'completed', 'refund_requested', 'refunded', 'expired', 'failed')),
    expires_at TEXT,
    meeting_link TEXT,
    documents_count INTEGER NOT NULL DEFAULT 0,
    refund_reason TEXT,
    offline_note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS patient_links (
    token TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    payment_id TEXT REFERENCES payments(id),
    appointment_id TEXT REFERENCES appointments(id),
    lead_id TEXT REFERENCES leads(id),
    patient_name TEXT NOT NULL,
    doctor_name TEXT NOT NULL,
    time_ist TEXT NOT NULL,
    time_local TEXT NOT NULL,
    meeting_link TEXT,
    documents_json TEXT NOT NULL DEFAULT '[]',
    expires_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS webhook_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    event_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    received_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (provider, event_id)
);

CREATE TABLE IF NOT EXISTS usage_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    metric TEXT NOT NULL CHECK (metric IN ('ai_minutes', 'whatsapp_messages')),
    units REAL NOT NULL DEFAULT 0,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    monthly_inr REAL NOT NULL,
    ai_minutes_limit INTEGER NOT NULL,
    whatsapp_limit INTEGER NOT NULL,
    users_limit INTEGER NOT NULL,
    branches_limit INTEGER NOT NULL,
    overage_rate_inr REAL NOT NULL DEFAULT 6.0
);

CREATE TABLE IF NOT EXISTS subscriptions (
    tenant_id TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
    plan_id TEXT NOT NULL REFERENCES plans(id),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'past_due', 'suspended')),
    failed_retries INTEGER NOT NULL DEFAULT 0,
    renews_on TEXT NOT NULL DEFAULT '2027-01-01',
    plan_change_requested TEXT
);

CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    financial_year INTEGER NOT NULL,
    seq_no INTEGER NOT NULL,
    invoice_no TEXT NOT NULL UNIQUE,
    period TEXT NOT NULL,
    taxable_inr REAL NOT NULL,
    gst_rate REAL NOT NULL DEFAULT 18.00,
    gst_inr REAL NOT NULL,
    total_inr REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'issued' CHECK (status IN ('issued', 'paid', 'overdue', 'void')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (tenant_id, financial_year, seq_no)
);

CREATE TABLE IF NOT EXISTS payment_retries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    attempt_no INTEGER NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    attempted_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id),
    actor_name TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}',
    ip TEXT,
    at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TRIGGER IF NOT EXISTS audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TRIGGER IF NOT EXISTS audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TABLE IF NOT EXISTS password_resets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def _resolve_db_path() -> Path:
    db_path = Path(settings.sqlite_path)
    if not db_path.is_absolute():
        backend_root = Path(__file__).resolve().parents[2]
        db_path = backend_root / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


def get_connection(db_path_override: str | None = None) -> sqlite3.Connection | PgCompatConnection:
    if not settings.use_sqlite and db_path_override is None:
        return PgCompatConnection(settings.database_url)
    target = ":memory:" if db_path_override == ":memory:" else str(Path(db_path_override) if db_path_override else _resolve_db_path())
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if target != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection | PgCompatConnection | None = None) -> None:
    own = conn is None
    active = conn or get_connection()
    try:
        if getattr(active, "is_postgres", False):
            pg_migration = Path(__file__).resolve().parents[2] / "migrations" / "pg_app_tables.sql"
            active.run_sql_file(pg_migration)  # type: ignore[union-attr]
        else:
            active.executescript(SCHEMA_SQL)
        seed_demo_data(active)  # type: ignore[arg-type]
        active.commit()
    finally:
        if own:
            active.close()


def seed_demo_data(conn: sqlite3.Connection) -> None:
    existing = conn.execute("SELECT 1 FROM tenants WHERE id = 'ten-sreerudra'").fetchone()
    if existing:
        return

    conn.execute(
        "INSERT INTO tenants (id, name, subdomain, status, ai_minutes_limit) VALUES (?, ?, ?, ?, ?)",
        ("ten-sreerudra", "Sreerudra Ayurveda Multispeciality Hospital", "sreerudra", "pilot", 10000),
    )
    conn.execute(
        "INSERT INTO tenants (id, name, subdomain, status, ai_minutes_limit) VALUES (?, ?, ?, ?, ?)",
        ("ten-kottakkal", "Kottakkal Demo Care Clinic", "kottakkal-demo", "pilot", 3000),
    )

    branches = [
        ("br-alappuzha", "ten-sreerudra", "Alappuzha (HQ)", "ALP", "open", None, "Mon–Sat · 09:00 – 17:00 IST", "+91 477 2266778", "+91 98479 48218", "Kaithavana, Alappuzha, Kerala 688003 (behind Kaithavana Church)", "+91 90379 03333"),
        ("br-tvm", "ten-sreerudra", "Thiruvananthapuram", "TVM", "open", None, "Mon–Sat · 09:30 – 17:00 IST", "+91 471 2590045", "+91 95677 48218", "Kallampally, Sreekariyam, Thiruvananthapuram, Kerala 695017", "+91 90379 03333"),
        ("br-kochi", "ten-sreerudra", "Kochi", "COK", "opening_soon", "2026-12-20", "Opening soon (enquiries collected · bookings open 20 Dec)", "+91 90379 03333", "+91 90379 03333", "Ernakulam Consultation Hub (Kakkanad / Edappally / Vyttila)", "+91 90379 03333"),
        ("br-ktk-main", "ten-kottakkal", "Kottakkal Main", "KTK", "open", None, "09:00 - 18:00 IST", "+91 483 274 9000", "+91 483 274 9001", "Kottakkal, Kerala", "+91 483 274 9001"),
    ]
    conn.executemany(
        """
        INSERT INTO branches (id, tenant_id, name, code, status, opens_on, hours_label, phone, front_desk_phone, address, emergency_phone)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        branches,
    )

    demo_hash = hash_password("Sreerudra@2026")
    demo_totp_secret_enc = encrypt_secret("JBSWY3DPEHPK3PXP")
    users = [
        ("usr-mgmt", "ten-sreerudra", "Dr. Nair (Management)", "mgmt@sreerudra.in", "+91 98470 10001", "management", "Hospital management", demo_hash, 1, demo_totp_secret_enc, 1, '["br-alappuzha", "br-tvm", "br-kochi"]'),
        ("usr-bm-alp", "ten-sreerudra", "Meera Menon", "meera@sreerudra.in", "+91 98470 10002", "branch_manager", "Branch Manager · Alappuzha", demo_hash, 1, demo_totp_secret_enc, 1, '["br-alappuzha"]'),
        ("usr-fo-1", "ten-sreerudra", "Devika S.", "devika@sreerudra.in", "+91 98470 10003", "front_office", "Front Office · Alappuzha", demo_hash, 0, "", 1, '["br-alappuzha"]'),
        ("usr-doc-1", "ten-sreerudra", "Dr. Amritha R. S.", "amritha@sreerudra.in", "+91 98470 10004", "doctor", "Senior Consultant · Proctology & Orthopaedics", demo_hash, 0, "", 1, '["br-alappuzha"]'),
        ("usr-mkt", "ten-sreerudra", "Kiran Raj", "kiran@sreerudra.in", "+91 98470 10005", "marketing", "Marketing team", demo_hash, 0, "", 1, '["br-alappuzha", "br-tvm", "br-kochi"]'),
        ("usr-plat", "ten-sreerudra", "MarketBytes Support", "support@marketbytes.in", "+91 98470 10006", "platform_admin", "Platform admin", demo_hash, 1, demo_totp_secret_enc, 1, '[]'),
        ("usr-ktk-mgmt", "ten-kottakkal", "Dr. Harish", "harish@kottakkal-demo.in", "+91 98470 20001", "management", "Hospital management", demo_hash, 1, demo_totp_secret_enc, 1, '["br-ktk-main"]'),
    ]
    conn.executemany(
        """
        INSERT INTO users (id, tenant_id, name, email, phone, role, designation, password_hash, mfa_enabled, mfa_secret_enc, on_duty, branch_ids_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    conn.execute(
        "INSERT INTO contacts (id, tenant_id, phone_e164, country, local_time_label, language, opted_out, consent_whatsapp) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("cnt-1001", "ten-sreerudra", "+919847122310", "India", "IST", "ml", 0, 1),
    )
    conn.execute(
        "INSERT INTO patients (id, tenant_id, contact_id, name, relation) VALUES (?, ?, ?, ?, ?)",
        ("pat-1001", "ten-sreerudra", "cnt-1001", "Lakshmi Amma", "Self"),
    )
    conn.execute(
        """
        INSERT INTO leads (id, tenant_id, branch_id, contact_id, patient_id, lead_no, name, phone, language, source, source_detail, concern, stage, priority, owner_id, next_action, next_action_due, ai_summary)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ("lead-1001", "ten-sreerudra", "br-alappuzha", "cnt-1001", "pat-1001", 1001, "Lakshmi Amma", "+91 98471 22310", "ml", "meta_lead_ad", "Meta Panchakarma Campaign", "Lower back pain / Panchakarma", "qualified", "hot", "usr-fo-1", "Confirm slot with Dr. Amritha", "Today · 16:30 IST", "AI-written: Interested in 7-day Kati Vasti at Alappuzha."),
    )
    conn.execute(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("tl-1001", "ten-sreerudra", "lead-1001", "whatsapp", "Initial Meta Lead Welcome", "Sent Malayalam Panchakarma greeting template.", "AI Receptionist"),
    )
    conn.execute(
        "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("tsk-1001", "ten-sreerudra", "lead-1001", "br-alappuzha", "usr-fo-1", "Confirm slot with Dr. Amritha", "Today · 16:30 IST"),
    )
    conn.executemany(
        "INSERT INTO doctors (id, tenant_id, branch_id, name, qualifications, specialty, fee_inr, fee_usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("doc-vishnu", "ten-sreerudra", "br-alappuzha", "Dr. K. S. Vishnu Nampoothiry", "BAMS, MD (Ayurveda), PGDYT, MSc Yoga", "Ayurvedic Oncology, Classical Panchakarma, Neurological & Stroke Rehab, Spine", 750, 25),
            ("doc-rabith", "ten-sreerudra", "br-alappuzha", "Dr. Rabith K. Rajan", "BAMS, PGDYT", "General Ayurvedic Medicine, Panchakarma, Yoga Therapy, IPD Management", 500, 15),
            ("doc-amritha", "ten-sreerudra", "br-alappuzha", "Dr. Amritha R. S.", "MS (Ayurveda)", "Proctology (Anorectal Disorders), Orthopaedics, Joint Diseases & Spine", 500, 15),
            ("doc-reshma", "ten-sreerudra", "br-alappuzha", "Dr. Reshma Paul", "BAMS", "Dermatology (Psoriasis, Eczema, Vitiligo), Siddha & Ayurvedic Medicine", 450, 15),
            ("doc-hashim", "ten-sreerudra", "br-alappuzha", "Dr. Muhammed Hashim A. P.", "BAMS, PGD Kshara Karma", "Ksharasoothra & Proctology (Fistula, Fissure, Pilonidal Sinus, Piles)", 500, 15),
            ("doc-rasheed", "ten-sreerudra", "br-tvm", "Dr. Abdul Rasheed", "Rtd. Joint Director, ISM", "Internal Medicine, Geriatric Healthcare, Metabolic & Lifestyle Disorders", 500, 15),
            ("doc-maya", "ten-sreerudra", "br-alappuzha", "Dr. Maya Lakshmi Vishnu Nampoothiry", "M.Sc, MBA, B.Ed, Ph.D", "Managing Director · Administration & Patient Coordination", 0, 0),
        ],
    )
    schedules = []
    for day in range(0, 5):  # Mon-Fri
        schedules.append((f"sch-vis-{day}", "ten-sreerudra", "doc-vishnu", "br-alappuzha", day, "09:00", "14:00", 30))
        schedules.append((f"sch-ras-{day}", "ten-sreerudra", "doc-rasheed", "br-tvm", day, "09:00", "13:00", 30))
    for day in range(0, 6):  # Mon-Sat
        schedules.append((f"sch-rab-{day}", "ten-sreerudra", "doc-rabith", "br-alappuzha", day, "09:00", "17:00", 30))
        schedules.append((f"sch-amr-{day}", "ten-sreerudra", "doc-amritha", "br-alappuzha", day, "10:00", "16:00", 30))
        schedules.append((f"sch-may-{day}", "ten-sreerudra", "doc-maya", "br-alappuzha", day, "09:00", "17:00", 30))
    for day in (0, 2, 4, 5):  # Mon, Wed, Fri, Sat
        schedules.append((f"sch-res-{day}", "ten-sreerudra", "doc-reshma", "br-alappuzha", day, "10:00", "16:00", 30))
    for day in range(1, 6):  # Tue-Sat
        schedules.append((f"sch-has-{day}", "ten-sreerudra", "doc-hashim", "br-alappuzha", day, "09:30", "16:30", 30))
    conn.executemany(
        "INSERT INTO doctor_schedules (id, tenant_id, doctor_id, branch_id, day_of_week, start_time, end_time, slot_minutes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        schedules,
    )
    conn.executemany(
        "INSERT INTO kb_entries (id, tenant_id, title, category, branch_scope, language, content, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("kb-oncology", "ten-sreerudra", "Ayurvedic Oncology (Cancer Supportive Care)", "Specialty", "Alappuzha (HQ)", "both", "Physician-led integrative supportive care under Dr. K. S. Vishnu Nampoothiry to improve quality of life, maintain Ojas/immunity, and reduce chemo/radiation side effects (prior appointment mandatory).", "published"),
            ("kb-spine", "ten-sreerudra", "Spine, Joint & Orthopaedic Care", "Specialty", "All branches", "both", "Low back pain, cervical spondylosis, slip disc, spinal stenosis, sciatica, osteoarthritis, rheumatoid arthritis, gout, frozen shoulder. Therapies: Kati Vasti, Greeva Vasti, Janu Vasti, Elakizhi, Podikizhi, Pizhichil, Lepanam.", "published"),
            ("kb-neuro", "ten-sreerudra", "Neurology, Stroke Rehab & Mental Health", "Specialty", "All branches", "both", "Post-stroke paralysis, Parkinson's, MS, Dementia, Trigeminal Neuralgia, Migraine, Vertigo, Insomnia, stress & anxiety. Therapies: Shirodhara, Shirovasti, Nasyam, Medhya Rasayanas, Yoga.", "published"),
            ("kb-pediatrics", "ten-sreerudra", "Pediatrics & Neurodevelopmental Care (Autism)", "Specialty", "Alappuzha (HQ)", "both", "Holistic ASD and developmental delay management using Medhya Ghritas, Nasya, Shirodhara, and gentle Yoga therapy.", "published"),
            ("kb-proctology", "ten-sreerudra", "Proctology & Anorectal Clinic (Ksharasoothra)", "Specialty", "All branches", "both", "Classical non-surgical medicated thread (Ksharasoothra) therapy for Anal Fistula, Anal Fissure, Pilonidal Sinus, and Hemorrhoids/Piles with low recurrence (Dr. Amritha R. S. & Dr. Muhammed Hashim A. P.).", "published"),
            ("kb-derm", "ten-sreerudra", "Dermatology & Cosmetology (Ayurveda + Siddha)", "Specialty", "All branches", "both", "Treatment for Psoriasis, Eczema, Vitiligo, Urticaria, Lipoma, Allergic Dermatitis, hair fall, and pigmentation care.", "published"),
            ("kb-metabolic", "ten-sreerudra", "Metabolic & Lifestyle Disorders", "Specialty", "All branches", "both", "Obesity/weight loss (Udvartanam), Diabetes, Hypertension, High Cholesterol, Thyroid disorders, and Fatty Liver.", "published"),
            ("kb-women", "ten-sreerudra", "Women's Health & Post-Natal Care (Prasava Raksha)", "Specialty", "All branches", "both", "PCOD/PCOS, Fibroids, Infertility, and 28/45-day traditional Prasava Raksha mother and newborn recovery packages.", "published"),
            ("kb-panchakarma", "ten-sreerudra", "Classical Panchakarma, IPD Stays & Branch Info", "Panchakarma & IPD", "Alappuzha & TVM", "both", "Alappuzha (Kaithavana, +91 477 2266778 / +91 98479 48218) & TVM (Sreekariyam, +91 471 2590045 / +91 95677 48218) offer private/shared IPD rooms, Pathya Ahara kitchen, 24/7 nursing, and 7/14/21/28-day packages. Central Helpline: +91 90379 03333.", "published"),
        ],
    )
    conn.executemany(
        "INSERT INTO branch_agent_configs (branch_id, tenant_id, greeting_ml, greeting_en) VALUES (?, ?, ?, ?)",
        [
            ("br-alappuzha", "ten-sreerudra", "നമസ്കാരം, ശ്രീരുദ്ര ആയുർവേദ ആലപ്പുഴയിലേക്ക് സ്വാഗതം. എങ്ങനെയാണ് സഹായിക്കേണ്ടത്?", "Namaskaram, welcome to Sreerudra Ayurveda Alappuzha. How may I assist you?"),
            ("br-tvm", "ten-sreerudra", "നമസ്കാരം, ശ്രീരുദ്ര ആയുർവേദ തിരുവനന്തപുരത്തേക്ക് സ്വാഗതം.", "Namaskaram, welcome to Sreerudra Ayurveda Thiruvananthapuram."),
            ("br-kochi", "ten-sreerudra", "നമസ്കാരം, ശ്രീരുദ്ര കൊച്ചി ശാഖ ഉടൻ പ്രവർത്തനം ആരംഭിക്കുന്നു.", "Namaskaram, Sreerudra Kochi branch opens soon. I can note your enquiry."),
        ],
    )
    conn.execute(
        "INSERT INTO branch_routing_rules (branch_id, tenant_id, windows_json) VALUES (?, ?, ?)",
        ("br-alappuzha", "ten-sreerudra", '[{"window":"08:00-20:00","mode":"AI answers first"}]'),
    )
    conn.execute(
        "INSERT INTO conversations (id, tenant_id, branch_id, lead_id, contact_name, phone, handler, opted_out) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("conv-1001", "ten-sreerudra", "br-alappuzha", "lead-1001", "Lakshmi Amma", "+91 98471 22310", "ai", 0),
    )
    conn.execute(
        "INSERT INTO messages (id, tenant_id, conversation_id, sender, body) VALUES (?, ?, ?, ?, ?)",
        ("msg-1001", "ten-sreerudra", "conv-1001", "patient", "Namaskaram, I would like to book an OP visit for back pain."),
    )
    conn.executemany(
        "INSERT INTO voice_profiles (id, tenant_id, name, owner_name, owner_contact, provider_voice_id, type, status, consent_proof, consent_date, branch_ids_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("vc-lib-default", "ten-sreerudra", "Sreerudra Library Warm Female", "ElevenLabs Library", "", "lib_ml_warm_01", "library", "ready", "library-license", "2026-11-01", "[]"),
            ("vc-clone-devika", "ten-sreerudra", "Devika (Malayalam Front Desk)", "Devika S.", "+91 98470 10003", "mock_voice_devika_01", "cloned", "active", "consent-devika-2026.pdf", "2026-11-20", '["br-alappuzha"]'),
        ],
    )
    conn.executemany(
        "INSERT INTO message_templates (id, tenant_id, name, category, meta_status, body_en, body_ml) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("tpl-welcome", "ten-sreerudra", "sreerudra_welcome_ml", "UTILITY", "approved", "Namaskaram {{1}}, thank you for contacting Sreerudra Ayurveda.", "നമസ്കാരം {{1}}, ശ്രീരുദ്ര ആയുർവേദ ആശുപത്രിയിലേക്ക് സ്വാഗതം."),
            ("tpl-reminder", "ten-sreerudra", "op_visit_reminder_ml", "UTILITY", "approved", "Reminder: OP visit at {{1}} tomorrow.", "ഓർമ്മപ്പെടുത്തൽ: നാളെ {{1}} മണിക്ക് ഡോക്ടറുടെ അപ്പോയിന്റ്മെന്റ് ഉണ്ട്."),
            ("tpl-promo-pending", "ten-sreerudra", "seasonal_karkidaka_offer", "MARKETING", "pending", "Special Karkidaka Chikitsa camp.", "കർക്കടക ചികിത്സാ ക്യാമ്പ്."),
        ],
    )
    conn.executemany(
        "INSERT INTO cadence_rules (id, tenant_id, source, stage, day_label, channel, template_name) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("cad-1", "ten-sreerudra", "Meta Lead Ad", "New", "Day 0 (<1 min)", "WhatsApp", "sreerudra_welcome_ml"),
            ("cad-2", "ten-sreerudra", "Booked OP", "Booked", "Day -1 (18:00 IST)", "WhatsApp", "op_visit_reminder_ml"),
        ],
    )
    conn.executemany(
        "INSERT INTO notification_rules (id, tenant_id, event, in_app, whatsapp, email, recipients) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("ntf-missed", "ten-sreerudra", "missed_call", 1, 1, 0, "Front Office, Branch Manager"),
            ("ntf-complaint", "ten-sreerudra", "complaint_low_rating", 1, 1, 1, "Management, Branch Manager"),
            ("ntf-health", "ten-sreerudra", "integration_problem", 1, 1, 1, "Management, Platform Admin"),
        ],
    )
    conn.executemany(
        "INSERT INTO provider_health_checks (id, tenant_id, provider, status, message) VALUES (?, ?, ?, ?, ?)",
        [
            ("hc-exotel", "ten-sreerudra", "Exotel Telephony", "OK", "SIP & Webhook responding cleanly."),
            ("hc-eleven", "ten-sreerudra", "ElevenLabs Voice AI", "OK", "Mock local provider active."),
            ("hc-wa", "ten-sreerudra", "WhatsApp Cloud API", "OK", "Meta Tech Provider ready."),
        ],
    )
    conn.execute(
        "INSERT INTO lead_sources (id, tenant_id, kind, external_key, display_name, branch_id, default_language, owner_queue, leads_this_month) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("ls-meta-alp", "ten-sreerudra", "meta_lead_form", "form_alp_panchakarma", "Alappuzha Panchakarma Lead Form", "br-alappuzha", "ml", "Alappuzha Front Office", 18),
    )
    conn.execute(
        "INSERT INTO onboarding_progress (tenant_id, steps_json, went_live) VALUES (?, ?, 0)",
        ("ten-sreerudra", '{"1":true,"2":true,"3":false,"4":false,"5":false,"6":false,"7":false,"8":false}'),
    )
    from app.core.security import hash_api_key
    conn.execute(
        "INSERT INTO agent_credentials (id, tenant_id, branch_id, secret_hash, is_active) VALUES (?, ?, ?, ?, 1)",
        ("ag-alp", "ten-sreerudra", "br-alappuzha", hash_api_key("dev-agent-secret-alappuzha")),
    )
    conn.execute(
        "INSERT INTO web_api_keys (id, tenant_id, branch_id, key_prefix, key_hash, is_active) VALUES (?, ?, ?, ?, ?, 1)",
        ("wak-alp", "ten-sreerudra", "br-alappuzha", "sr_web_alp", hash_api_key("dev-web-form-secret"),),
    )
    conn.execute(
        "INSERT INTO call_sessions (id, tenant_id, branch_id, caller_phone, provider_conversation_id, status) VALUES (?, ?, ?, ?, ?, 'active')",
        ("cs-demo-1", "ten-sreerudra", "br-alappuzha", "+919847122310", "conv-eleven-demo-01"),
    )
    conn.execute(
        "INSERT INTO plans (id, name, monthly_inr, ai_minutes_limit, whatsapp_limit, users_limit, branches_limit, overage_rate_inr) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("plan-growth", "Growth Hospital Plan", 45000.0, 1500, 10000, 15, 5, 6.0),
    )
    conn.execute(
        "INSERT INTO subscriptions (tenant_id, plan_id, status, failed_retries, renews_on) VALUES (?, ?, 'active', 0, '2027-01-01')",
        ("ten-sreerudra", "plan-growth"),
    )
    conn.executemany(
        "INSERT INTO usage_events (id, tenant_id, metric, units) VALUES (?, ?, ?, ?)",
        [
            ("ue-1", "ten-sreerudra", "ai_minutes", 1210),
            ("ue-2", "ten-sreerudra", "whatsapp_messages", 4820),
        ],
    )
    conn.execute(
        "INSERT INTO invoices (id, tenant_id, financial_year, seq_no, invoice_no, period, taxable_inr, gst_rate, gst_inr, total_inr, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'paid')",
        ("inv-1", "ten-sreerudra", 2026, 1, "SR-2026-001", "Nov 2026", 45000.0, 18.0, 8100.0, 53100.0),
    )
    conn.executemany(
        """
        INSERT INTO payments (id, tenant_id, branch_id, appointment_id, lead_id, doctor_id, doctor_name, patient_name, country, time_ist, time_local, gateway, provider_order_id, payment_link, amount, currency, status, expires_at, meeting_link, documents_count)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("oc-1", "ten-sreerudra", "br-alappuzha", None, "lead-1001", "doc-vishnu", "Dr. K. S. Vishnu Nampoothiry", "Mathew Thomas", "UAE", "Tomorrow · 11:30 AM IST", "10:00 AM GST (Dubai)", "paypal", "pp_order_demo_1", "https://www.sandbox.paypal.com/checkoutnow?token=demo1", 25.0, "USD", "upcoming", "Paid", "https://meet.google.com/sr-mathew-demo", 2),
            ("oc-2", "ten-sreerudra", "br-alappuzha", None, "lead-1001", "doc-amritha", "Dr. Amritha R. S.", "Anitha Kumari", "India", "Today · 04:00 PM IST", "04:00 PM IST", "razorpay", "order_demo_oc2", "https://rzp.io/i/demo_oc2", 500.0, "INR", "awaiting_payment", "2099-01-01T00:00:00+00:00", None, 0),
        ],
    )
    conn.execute(
        "INSERT INTO patient_links (token, tenant_id, payment_id, appointment_id, lead_id, patient_name, doctor_name, time_ist, time_local, meeting_link, documents_json, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("demo", "ten-sreerudra", "oc-1", None, "lead-1001", "Mathew Thomas", "Dr. K. S. Vishnu Nampoothiry", "Tomorrow · 11:30 AM IST", "10:00 AM GST (Dubai)", "https://meet.google.com/sr-mathew-demo", '["blood_report_nov.pdf"]', "2099-01-01T00:00:00+00:00"),
    )

    # Rich local demo dataset across leads, appointments, calls, WhatsApp, IP admissions, follow-ups & feedback
    conn.executemany(
        "INSERT INTO contacts (id, tenant_id, phone_e164, country, local_time_label, language, opted_out, consent_whatsapp) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("cnt-1002", "ten-sreerudra", "+919447281901", "India", "IST", "ml", 0, 1),
            ("cnt-1003", "ten-sreerudra", "+971504819203", "UAE", "GST (Dubai)", "en", 0, 1),
            ("cnt-1004", "ten-sreerudra", "+919895104422", "India", "IST", "ml", 0, 1),
            ("cnt-1005", "ten-sreerudra", "+919744551108", "India", "IST", "ml", 0, 1),
            ("cnt-1006", "ten-sreerudra", "+919633189021", "India", "IST", "en", 0, 0),
        ],
    )
    conn.executemany(
        "INSERT INTO patients (id, tenant_id, contact_id, name, relation) VALUES (?, ?, ?, ?, ?)",
        [
            ("pat-1002", "ten-sreerudra", "cnt-1002", "Ramesh Nair", "Self"),
            ("pat-1003", "ten-sreerudra", "cnt-1003", "Mathew Thomas", "Self"),
            ("pat-1004", "ten-sreerudra", "cnt-1004", "Sathi Devi", "Mother"),
            ("pat-1005", "ten-sreerudra", "cnt-1005", "Arun Kumar", "Self"),
            ("pat-1006", "ten-sreerudra", "cnt-1006", "Meera Krishnan", "Self"),
        ],
    )
    conn.executemany(
        """
        INSERT INTO leads (id, tenant_id, branch_id, contact_id, patient_id, lead_no, name, phone, country, local_time_label, language, source, source_detail, concern, stage, priority, owner_id, next_action, next_action_due, ai_summary)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("lead-1002", "ten-sreerudra", "br-alappuzha", "cnt-1002", "pat-1002", 1002, "Ramesh Nair", "+91 94472 81901", "India", "IST", "ml", "call", "Alappuzha Inbound DID", "Knee osteoarthritis / Janu Vasti enquiry", "booked", "hot", "usr-fo-1", "Confirm morning OP check-in", "Tomorrow · 09:30 IST", "AI booked OP with Dr. Amritha R. S. (AYUR-4812)."),
            ("lead-1003", "ten-sreerudra", "br-alappuzha", "cnt-1003", "pat-1003", 1003, "Mathew Thomas", "+971 50 481 9203", "UAE", "GST (Dubai)", "en", "whatsapp", "NRI Online Consult Campaign", "Post-stroke neuro rehabilitation (video consult)", "booked", "hot", "usr-fo-1", "Share uploaded MRI with Dr. Vishnu", "Today · 18:00 IST", "Paid USD 25 via PayPal; Google Meet link dispatched."),
            ("lead-1004", "ten-sreerudra", "br-tvm", "cnt-1004", "pat-1004", 1004, "Sathi Devi", "+91 98951 04422", "India", "IST", "ml", "meta", "TVM Spine & Sciatica Ad", "Cervical spondylosis & radiating arm pain", "contacting", "warm", "usr-bm-alp", "Second call attempt in evening window", "Today · 17:30 IST", "Missed initial call; Day-0 WhatsApp welcome delivered."),
            ("lead-1005", "ten-sreerudra", "br-alappuzha", "cnt-1005", "pat-1005", 1005, "Arun Kumar", "+91 97445 51108", "India", "IST", "ml", "walk_in", "Alappuzha Front Desk", "Fistula / Ksharasoothra 14-day IP evaluation", "visited", "hot", "usr-fo-1", "Share 14-day IP room estimate", "Tomorrow · 11:00 IST", "Consulted Dr. Muhammed Hashim; advised Ksharasoothra IP stay."),
            ("lead-1006", "ten-sreerudra", "br-kochi", "cnt-1006", "pat-1006", 1006, "Meera Krishnan", "+91 96331 89021", "India", "IST", "en", "website", "Website Enquiry Form", "Psoriasis Panchakarma package (Kochi)", "nurture", "cold", "usr-fo-1", "Notify when Kochi branch OP opens", "Next week", "Queued for Kochi opening; prefers Saturday consultation."),
        ],
    )
    conn.executemany(
        "INSERT INTO lead_touches (id, tenant_id, lead_id, kind, title, detail, actor) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("tl-1002", "ten-sreerudra", "lead-1002", "call", "AI Inbound Booking Call", "Asha confirmed OP slot with Dr. Amritha R. S. (AYUR-4812).", "AI Receptionist"),
            ("tl-1003", "ten-sreerudra", "lead-1003", "payment", "PayPal Payment Verified", "Received USD 25.00; Google Meet link sent to WhatsApp.", "Payment Webhook"),
            ("tl-1004", "ten-sreerudra", "lead-1004", "whatsapp", "TVM Spine Welcome Sent", "Automated Malayalam welcome message sent within 1 min.", "AI Receptionist"),
            ("tl-1005", "ten-sreerudra", "lead-1005", "appointment", "OP Visit Completed", "Dr. Hashim advised Ksharasoothra + IP evaluation.", "Dr. Muhammed Hashim A. P."),
            ("tl-1006", "ten-sreerudra", "lead-1006", "note", "Kochi Pre-Opening Queue", "Caller requested notification once Kochi clinic opens.", "Front Office 1 (Devika)"),
        ],
    )
    conn.executemany(
        "INSERT INTO tasks (id, tenant_id, lead_id, branch_id, owner_id, title, due_at, completed) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("tsk-1002", "ten-sreerudra", "lead-1004", "br-tvm", "usr-fo-1", "Callback missed spine enquiry (Sathi Devi)", "Today · 17:30 IST", 0),
            ("tsk-1003", "ten-sreerudra", "lead-1005", "br-alappuzha", "usr-fo-1", "Send Ksharasoothra IP room estimate to Arun Kumar", "Tomorrow · 11:00 IST", 0),
            ("tsk-1004", "ten-sreerudra", "lead-1003", "br-alappuzha", "usr-fo-1", "Verify Dubai MRI upload before tele-consult", "Today · 18:00 IST", 1),
        ],
    )
    conn.executemany(
        "INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, patient_age, date, time_label, mode, status, confirmation_code, fee_amount, fee_currency, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("apt-demo-1", "ten-sreerudra", "br-alappuzha", "doc-amritha", "lead-1002", "Ramesh Nair", "54", "2026-12-15", "10:00", "in_person", "confirmed", "AYUR-4812", 500, "INR", "Knee osteoarthritis / Janu Vasti"),
            ("apt-demo-2", "ten-sreerudra", "br-alappuzha", "doc-vishnu", "lead-1003", "Mathew Thomas", "61", "2026-12-15", "11:30", "online", "confirmed", "AYUR-4890", 25, "USD", "Post-stroke rehab tele-consult (UAE)"),
            ("apt-demo-3", "ten-sreerudra", "br-tvm", "doc-rasheed", "lead-1004", "Sathi Devi", "58", "2026-12-16", "09:30", "in_person", "held", "AYUR-4901", 500, "INR", "Cervical spondylosis checkup"),
            ("apt-demo-4", "ten-sreerudra", "br-alappuzha", "doc-hashim", "lead-1005", "Arun Kumar", "39", "2026-12-15", "14:00", "in_person", "completed", "AYUR-4720", 500, "INR", "Ksharasoothra initial evaluation"),
        ],
    )
    conn.executemany(
        "INSERT INTO calls (id, tenant_id, branch_id, lead_id, provider_conversation_id, caller_name, phone, direction, language, handled_by, status, outcome, duration_sec, summary, sentiment, transcript_json, ai_actions_json, unanswered_question, flagged_for_kb) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                "call-201",
                "ten-sreerudra",
                "br-alappuzha",
                "lead-1002",
                "conv-demo-201",
                "Ramesh Nair",
                "+91 94472 81901",
                "inbound",
                "ml",
                "AI Receptionist",
                "completed",
                "Booked OP (AYUR-4812)",
                184,
                "Caller enquired about knee pain in Malayalam. Asha checked Alappuzha slots and booked Dr. Amritha R. S. at 10:00 AM.",
                "positive",
                '[{"speaker":"AI","text":"നമസ്കാരം, ശ്രീരുദ്ര ആയുർവേദ ഹോസ്പിറ്റലിലേക്ക് സ്വാഗതം. ഞാൻ ആശ. ഇന്ന് ഞാൻ താങ്കളെ എങ്ങനെ സഹായിക്കാം?","time":"00:02"},{"speaker":"Caller","text":"എനിക്ക് കുറച്ചു ദിവസമായി മുട്ടുവേദനയുണ്ട്, ആലപ്പുഴയിൽ ഡോക്ടറെ കാണണം.","time":"00:10"},{"speaker":"AI","text":"വേദന കാരണം താങ്കൾ ബുദ്ധിമുട്ടുന്നുണ്ടെന്ന് കേട്ടതിൽ വിഷമമുണ്ട്. ഡോക്ടർ അമൃത ആർ എസ് നാളെ രാവിലെ 10 മണിക്ക് ലഭ്യമാണ്. ബുക്ക് ചെയ്യട്ടെ?","time":"00:18"}]',
                '["check_availability(doc-amritha)", "book_appointment(AYUR-4812)", "whatsapp_confirmation"]',
                None,
                0,
            ),
            (
                "call-202",
                "ten-sreerudra",
                "br-tvm",
                "lead-1004",
                "conv-demo-202",
                "Sathi Devi",
                "+91 98951 04422",
                "inbound",
                "ml",
                "Front Office",
                "missed",
                "Missed call — callback queued",
                0,
                "Caller hung up after 18s ring at TVM desk; auto-created 15-minute callback task.",
                "neutral",
                "[]",
                '["create_lead(lead-1004)", "send_whatsapp_welcome"]',
                None,
                0,
            ),
            (
                "call-203",
                "ten-sreerudra",
                "br-alappuzha",
                "lead-1003",
                "conv-demo-203",
                "Mathew Thomas",
                "+971 50 481 9203",
                "inbound",
                "en",
                "AI Receptionist",
                "completed",
                "Online consultation payment sent",
                142,
                "UAE caller requested post-stroke tele-consult with Dr. Vishnu. Held 11:30 IST slot and sent PayPal USD 25 link.",
                "positive",
                '[{"speaker":"AI","text":"Good afternoon, welcome to Sreerudra Ayurveda Hospital. I am Asha.","time":"00:02"},{"speaker":"Caller","text":"I am calling from Dubai for a stroke rehab video consultation for my father.","time":"00:09"}]',
                '["check_availability(doc-vishnu)", "hold_slot(11:30)", "send_paypal_link"]',
                None,
                0,
            ),
            (
                "call-204",
                "ten-sreerudra",
                "br-kochi",
                "lead-1006",
                "conv-demo-204",
                "Meera Krishnan",
                "+91 96331 89021",
                "inbound",
                "en",
                "AI Receptionist",
                "completed",
                "KB gap flagged — Kochi parking",
                95,
                "Caller asked if Kochi clinic has dedicated wheelchair basement parking after opening.",
                "neutral",
                '[{"speaker":"Caller","text":"Does your upcoming Kochi clinic have basement wheelchair parking?","time":"00:24"},{"speaker":"AI","text":"I do not have confirmed parking details for our Kochi clinic yet. Let me arrange a callback from our coordinator.","time":"00:31"}]',
                '["create_callback_task", "flag_kb_question"]',
                "Does the upcoming Kochi clinic have basement wheelchair parking?",
                1,
            ),
        ],
    )
    conn.executemany(
        "INSERT INTO conversations (id, tenant_id, branch_id, lead_id, contact_name, phone, handler, opted_out) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("conv-1002", "ten-sreerudra", "br-alappuzha", "lead-1002", "Ramesh Nair", "+91 94472 81901", "ai", 0),
            ("conv-1003", "ten-sreerudra", "br-alappuzha", "lead-1003", "Mathew Thomas", "+971 50 481 9203", "staff", 0),
        ],
    )
    conn.executemany(
        "INSERT INTO messages (id, tenant_id, conversation_id, sender, body) VALUES (?, ?, ?, ?, ?)",
        [
            ("msg-1002", "ten-sreerudra", "conv-1002", "ai", "നമസ്കാരം രമേശ് നായർ, താങ്കളുടെ അപ്പോയിന്റ്മെന്റ് (AYUR-4812) ഡോ. അമൃതയുമായി സ്ഥിരീകരിച്ചിരിക്കുന്നു."),
            ("msg-1003", "ten-sreerudra", "conv-1003", "patient", "Uploaded father's MRI report to the patient link."),
            ("msg-1004", "ten-sreerudra", "conv-1003", "staff", "Thank you Mathew, Dr. Vishnu will review before 11:30 AM IST."),
        ],
    )
    conn.executemany(
        "INSERT INTO admissions (id, tenant_id, branch_id, lead_id, patient_name, treatment, stage, estimate_inr) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("adm-1", "ten-sreerudra", "br-alappuzha", "lead-1001", "Lakshmi Amma", "14-Day Classical Panchakarma & Kati Vasti", "estimate_shared", 38500),
            ("adm-2", "ten-sreerudra", "br-alappuzha", "lead-1005", "Arun Kumar", "Ksharasoothra IPD Stay (10 Days)", "doctor_review", 29000),
            ("adm-3", "ten-sreerudra", "br-tvm", "lead-1004", "Sathi Devi", "Cervical Spine Greeva Vasti IPD", "enquiry", 34000),
        ],
    )
    conn.executemany(
        "INSERT INTO treatment_follow_ups (id, tenant_id, branch_id, lead_id, patient_name, treatment, day_label, status, due_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("fu-1", "ten-sreerudra", "br-alappuzha", "lead-1005", "Arun Kumar", "Ksharasoothra Thread Change Review", "Day 7 review", "pending", "Tomorrow · 10:30 IST"),
            ("fu-2", "ten-sreerudra", "br-alappuzha", "lead-1002", "Ramesh Nair", "Janu Vasti Therapy Day-3 Check", "Day 3 review", "scheduled", "18 Dec · 11:00 IST"),
        ],
    )
    conn.executemany(
        "INSERT INTO feedback (id, tenant_id, branch_id, lead_id, patient_name, rating, comment, complaint_step, promos_paused) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("fb-1", "ten-sreerudra", "br-alappuzha", "lead-1005", "Arun Kumar", 5, "Very clean rooms and clear Malayalam guidance from reception.", "resolved", 0),
            ("fb-2", "ten-sreerudra", "br-tvm", "lead-1004", "Sathi Devi", 2, "Waited 25 minutes on call before getting a callback.", "open", 1),
        ],
    )



def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = get_connection()
    init_db(conn)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
