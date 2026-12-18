-- PostgreSQL 16 runtime application schema (lives in 'app' schema alongside public schema.sql)
CREATE SCHEMA IF NOT EXISTS app;
SET search_path TO app, public;

CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    subdomain TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pilot',
    ai_minutes_limit INTEGER NOT NULL DEFAULT 10000,
    support_access_approved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
    UNIQUE (tenant_id, phone_e164)
);

CREATE TABLE IF NOT EXISTS patients (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    contact_id TEXT NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    relation TEXT NOT NULL DEFAULT 'Self',
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    updated_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    started_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    last_message_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender TEXT NOT NULL CHECK (sender IN ('patient', 'ai', 'staff')),
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    checked_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
);

CREATE TABLE IF NOT EXISTS integrations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_connected',
    config_enc TEXT NOT NULL DEFAULT '',
    webhook_url TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
);

CREATE TABLE IF NOT EXISTS webhook_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    provider TEXT NOT NULL,
    event_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    received_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
    UNIQUE (provider, event_id)
);

CREATE TABLE IF NOT EXISTS usage_events (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    metric TEXT NOT NULL CHECK (metric IN ('ai_minutes', 'whatsapp_messages')),
    units REAL NOT NULL DEFAULT 0,
    recorded_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')),
    UNIQUE (tenant_id, financial_year, seq_no)
);

CREATE TABLE IF NOT EXISTS payment_retries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    attempt_no INTEGER NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    attempted_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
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
    at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
);

CREATE TABLE IF NOT EXISTS password_resets (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS'))
);

CREATE OR REPLACE FUNCTION app.prevent_audit_mutation() RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_log_no_update ON app.audit_log;
CREATE TRIGGER audit_log_no_update
BEFORE UPDATE OR DELETE ON app.audit_log
FOR EACH ROW EXECUTE FUNCTION app.prevent_audit_mutation();

-- Tenant Row-Level Security (enforced whenever app.tenant_id session setting is active)
ALTER TABLE app.branches ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.branches FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_branches ON app.branches;
CREATE POLICY tenant_isolation_branches ON app.branches USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.users FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_users ON app.users;
CREATE POLICY tenant_isolation_users ON app.users USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.contacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.contacts FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_contacts ON app.contacts;
CREATE POLICY tenant_isolation_contacts ON app.contacts USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.patients ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.patients FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_patients ON app.patients;
CREATE POLICY tenant_isolation_patients ON app.patients USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.leads FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_leads ON app.leads;
CREATE POLICY tenant_isolation_leads ON app.leads USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.lead_touches ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.lead_touches FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_lead_touches ON app.lead_touches;
CREATE POLICY tenant_isolation_lead_touches ON app.lead_touches USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.tasks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_tasks ON app.tasks;
CREATE POLICY tenant_isolation_tasks ON app.tasks USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.doctors ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.doctors FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_doctors ON app.doctors;
CREATE POLICY tenant_isolation_doctors ON app.doctors USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.doctor_schedules ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.doctor_schedules FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_doctor_schedules ON app.doctor_schedules;
CREATE POLICY tenant_isolation_doctor_schedules ON app.doctor_schedules USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.doctor_leaves ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.doctor_leaves FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_doctor_leaves ON app.doctor_leaves;
CREATE POLICY tenant_isolation_doctor_leaves ON app.doctor_leaves USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.appointments ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.appointments FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_appointments ON app.appointments;
CREATE POLICY tenant_isolation_appointments ON app.appointments USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.kb_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.kb_entries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_kb_entries ON app.kb_entries;
CREATE POLICY tenant_isolation_kb_entries ON app.kb_entries USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.branch_agent_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.branch_agent_configs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_branch_agent_configs ON app.branch_agent_configs;
CREATE POLICY tenant_isolation_branch_agent_configs ON app.branch_agent_configs USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.branch_routing_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.branch_routing_rules FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_branch_routing_rules ON app.branch_routing_rules;
CREATE POLICY tenant_isolation_branch_routing_rules ON app.branch_routing_rules USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.calls ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.calls FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_calls ON app.calls;
CREATE POLICY tenant_isolation_calls ON app.calls USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.escalation_tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.escalation_tickets FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_escalation_tickets ON app.escalation_tickets;
CREATE POLICY tenant_isolation_escalation_tickets ON app.escalation_tickets USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.conversations FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_conversations ON app.conversations;
CREATE POLICY tenant_isolation_conversations ON app.conversations USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.messages FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_messages ON app.messages;
CREATE POLICY tenant_isolation_messages ON app.messages USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.admissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.admissions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_admissions ON app.admissions;
CREATE POLICY tenant_isolation_admissions ON app.admissions USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.treatment_follow_ups ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.treatment_follow_ups FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_treatment_follow_ups ON app.treatment_follow_ups;
CREATE POLICY tenant_isolation_treatment_follow_ups ON app.treatment_follow_ups USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.feedback FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_feedback ON app.feedback;
CREATE POLICY tenant_isolation_feedback ON app.feedback USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.voice_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.voice_profiles FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_voice_profiles ON app.voice_profiles;
CREATE POLICY tenant_isolation_voice_profiles ON app.voice_profiles USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.lead_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.lead_sources FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_lead_sources ON app.lead_sources;
CREATE POLICY tenant_isolation_lead_sources ON app.lead_sources USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.notification_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.notification_rules FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_notification_rules ON app.notification_rules;
CREATE POLICY tenant_isolation_notification_rules ON app.notification_rules USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.provider_health_checks ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.provider_health_checks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_provider_health_checks ON app.provider_health_checks;
CREATE POLICY tenant_isolation_provider_health_checks ON app.provider_health_checks USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.integrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.integrations FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_integrations ON app.integrations;
CREATE POLICY tenant_isolation_integrations ON app.integrations USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.web_api_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.web_api_keys FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_web_api_keys ON app.web_api_keys;
CREATE POLICY tenant_isolation_web_api_keys ON app.web_api_keys USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.message_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.message_templates FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_message_templates ON app.message_templates;
CREATE POLICY tenant_isolation_message_templates ON app.message_templates USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.cadence_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.cadence_rules FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_cadence_rules ON app.cadence_rules;
CREATE POLICY tenant_isolation_cadence_rules ON app.cadence_rules USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.onboarding_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.onboarding_progress FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_onboarding_progress ON app.onboarding_progress;
CREATE POLICY tenant_isolation_onboarding_progress ON app.onboarding_progress USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.agent_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.agent_credentials FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_agent_credentials ON app.agent_credentials;
CREATE POLICY tenant_isolation_agent_credentials ON app.agent_credentials USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.call_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.call_sessions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_call_sessions ON app.call_sessions;
CREATE POLICY tenant_isolation_call_sessions ON app.call_sessions USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.payments FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_payments ON app.payments;
CREATE POLICY tenant_isolation_payments ON app.payments USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.patient_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.patient_links FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_patient_links ON app.patient_links;
CREATE POLICY tenant_isolation_patient_links ON app.patient_links USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.webhook_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.webhook_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_webhook_events ON app.webhook_events;
CREATE POLICY tenant_isolation_webhook_events ON app.webhook_events USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.usage_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.usage_events FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_usage_events ON app.usage_events;
CREATE POLICY tenant_isolation_usage_events ON app.usage_events USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.subscriptions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_subscriptions ON app.subscriptions;
CREATE POLICY tenant_isolation_subscriptions ON app.subscriptions USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.invoices FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_invoices ON app.invoices;
CREATE POLICY tenant_isolation_invoices ON app.invoices USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.payment_retries ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.payment_retries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_payment_retries ON app.payment_retries;
CREATE POLICY tenant_isolation_payment_retries ON app.payment_retries USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.audit_log FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_audit_log ON app.audit_log;
CREATE POLICY tenant_isolation_audit_log ON app.audit_log USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
ALTER TABLE app.password_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE app.password_resets FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_password_resets ON app.password_resets;
CREATE POLICY tenant_isolation_password_resets ON app.password_resets USING (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (COALESCE(current_setting('app.tenant_id', true), '') = '' OR tenant_id = current_setting('app.tenant_id', true));
