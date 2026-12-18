-- Sreerudra AI Receptionist platform: initial schema (PostgreSQL 16)
-- Multi-tenant. Every tenant row carries tenant_id and is protected by row-level security.
-- Composite foreign keys (tenant_id, x_id) stop one tenant's row pointing at another's.
BEGIN;

CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ---------- tenancy and identity ----------
CREATE TABLE tenants (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  slug        text NOT NULL UNIQUE,
  name        text NOT NULL,
  plan        text NOT NULL DEFAULT 'standard',
  status      text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','closed')),
  settings    jsonb NOT NULL DEFAULT '{}',
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE branches (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenants(id),
  name          text NOT NULL,
  address       text,
  map_url       text,
  timezone      text NOT NULL DEFAULT 'Asia/Kolkata',
  status        text NOT NULL DEFAULT 'open' CHECK (status IN ('open','opening_soon','closed')),
  opens_on      date,
  working_hours jsonb NOT NULL DEFAULT '{}',
  holidays      date[] NOT NULL DEFAULT '{}',
  ai_paused     boolean NOT NULL DEFAULT false,
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, name)
);

CREATE TABLE app_users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenants(id),
  name          text NOT NULL,
  email         text,
  phone_e164    text,
  password_hash text,
  mfa_enabled   boolean NOT NULL DEFAULT false,
  is_active     boolean NOT NULL DEFAULT true,
  on_duty       boolean NOT NULL DEFAULT false,
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, email),
  CHECK (email IS NOT NULL OR phone_e164 IS NOT NULL)
);

CREATE TABLE user_roles (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  user_id   uuid NOT NULL,
  branch_id uuid,                       -- NULL = all branches
  role      text NOT NULL CHECK (role IN ('management','branch_manager','front_office','doctor','marketing')),
  FOREIGN KEY (tenant_id, user_id)   REFERENCES app_users(tenant_id, id),
  FOREIGN KEY (tenant_id, branch_id) REFERENCES branches(tenant_id, id),
  UNIQUE NULLS NOT DISTINCT (user_id, branch_id, role)
);

-- ---------- contacts, patients, leads ----------
CREATE TABLE contacts (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id          uuid NOT NULL REFERENCES tenants(id),
  phone_e164         text NOT NULL CHECK (phone_e164 ~ '^\+[1-9][0-9]{6,14}$'),
  name               text,
  email              text,
  preferred_language text NOT NULL DEFAULT 'ml',
  country            text,
  timezone           text,
  created_at         timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, phone_e164)
);

CREATE TABLE patients (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL,
  contact_id    uuid NOT NULL,
  name          text NOT NULL,
  date_of_birth date,
  relation      text,
  hms_ref       text,
  FOREIGN KEY (tenant_id, contact_id) REFERENCES contacts(tenant_id, id),
  UNIQUE (tenant_id, id)
);

CREATE TABLE campaigns (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenants(id),
  name            text NOT NULL,
  source          text NOT NULL,
  tracking_tag    text,
  tracking_number text,
  spend           numeric(12,2),
  UNIQUE (tenant_id, id)
);

CREATE TABLE leads (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id          uuid NOT NULL,
  lead_no            bigint GENERATED ALWAYS AS IDENTITY,
  contact_id         uuid NOT NULL,
  patient_id         uuid,
  branch_id          uuid NOT NULL,
  campaign_id        uuid,
  source             text NOT NULL CHECK (source IN ('meta','website','whatsapp','call','walk_in','referral','import','other')),
  concern            text,
  stage              text NOT NULL DEFAULT 'new' CHECK (stage IN ('new','contacting','qualified','booked','visited','follow_up','nurture','won','lost')),
  priority           text NOT NULL DEFAULT 'warm' CHECK (priority IN ('hot','warm','cold')),
  owner_id           uuid,
  next_action        text,
  next_action_due    timestamptz,
  close_reason       text CHECK (close_reason IN ('UNREACHABLE','NOT_INTERESTED','COST','DISTANCE','OTHER_PROVIDER','POSTPONED','TIMING','DOCTOR_UNAVAILABLE','NOT_SUITABLE','NO_RESPONSE_AFTER_NO_SHOW','WRONG_OR_SPAM','OTHER')),
  close_note         text,
  created_at         timestamptz NOT NULL DEFAULT now(),
  first_contacted_at timestamptz,
  closed_at          timestamptz,
  FOREIGN KEY (tenant_id, contact_id)  REFERENCES contacts(tenant_id, id),
  FOREIGN KEY (tenant_id, patient_id)  REFERENCES patients(tenant_id, id),
  FOREIGN KEY (tenant_id, branch_id)   REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, campaign_id) REFERENCES campaigns(tenant_id, id),
  FOREIGN KEY (tenant_id, owner_id)    REFERENCES app_users(tenant_id, id),
  UNIQUE (tenant_id, id),
  CONSTRAINT open_lead_has_next_action CHECK (
    stage IN ('won','lost') OR (owner_id IS NOT NULL AND next_action IS NOT NULL AND next_action_due IS NOT NULL)),
  CONSTRAINT lost_lead_has_reason CHECK (stage <> 'lost' OR close_reason IS NOT NULL),
  CONSTRAINT other_reason_has_note CHECK (close_reason IS DISTINCT FROM 'OTHER' OR close_note IS NOT NULL)
);
-- One open lead per patient (or per contact while the patient is unknown).
CREATE UNIQUE INDEX one_open_lead ON leads (tenant_id, contact_id, patient_id) NULLS NOT DISTINCT
  WHERE stage NOT IN ('won','lost');
CREATE INDEX leads_queue ON leads (tenant_id, branch_id, stage, next_action_due);
CREATE INDEX leads_owner ON leads (tenant_id, owner_id, next_action_due) WHERE stage NOT IN ('won','lost');

CREATE TABLE lead_touches (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL,
  lead_id     uuid NOT NULL,
  source      text NOT NULL,
  campaign_id uuid,
  external_id text,
  payload     jsonb NOT NULL DEFAULT '{}',
  created_at  timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, lead_id)     REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, campaign_id) REFERENCES campaigns(tenant_id, id),
  UNIQUE (tenant_id, source, external_id)
);

CREATE TABLE activities (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id  uuid NOT NULL,
  lead_id    uuid NOT NULL,
  actor_type text NOT NULL CHECK (actor_type IN ('user','ai','system','patient')),
  actor_id   uuid,
  kind       text NOT NULL,
  data       jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, lead_id) REFERENCES leads(tenant_id, id)
);
CREATE INDEX activities_timeline ON activities (tenant_id, lead_id, created_at DESC);

CREATE TABLE tasks (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL,
  lead_id       uuid NOT NULL,
  branch_id     uuid NOT NULL,
  type          text NOT NULL CHECK (type IN ('first_contact','follow_up','callback','no_show','complaint','payment_pending','report_review','reschedule')),
  assignee_id   uuid,
  due_at        timestamptz NOT NULL,
  status        text NOT NULL DEFAULT 'open' CHECK (status IN ('open','done','cancelled')),
  outcome       text,
  snooze_reason text,
  completed_at  timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, lead_id)     REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, branch_id)   REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, assignee_id) REFERENCES app_users(tenant_id, id)
);
CREATE INDEX tasks_due ON tasks (tenant_id, assignee_id, due_at) WHERE status = 'open';

-- ---------- calls and messages ----------
CREATE TABLE calls (
  id                       uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id                uuid NOT NULL,
  branch_id                uuid NOT NULL,
  lead_id                  uuid,
  contact_id               uuid,
  direction                text NOT NULL CHECK (direction IN ('inbound','outbound')),
  purpose                  text,
  from_number              text,
  to_number                text,
  handled_by               text NOT NULL DEFAULT 'none' CHECK (handled_by IN ('ai','staff','ai_then_staff','none')),
  staff_id                 uuid,
  provider_call_sid        text UNIQUE,
  provider_conversation_id text UNIQUE,
  started_at               timestamptz NOT NULL DEFAULT now(),
  duration_seconds         integer CHECK (duration_seconds >= 0),
  status                   text NOT NULL DEFAULT 'ringing' CHECK (status IN ('ringing','in_progress','completed','missed','failed')),
  outcome                  text,
  language                 text,
  summary                  text,
  transcript               jsonb,
  recording_key            text,
  FOREIGN KEY (tenant_id, branch_id)  REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, lead_id)    REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, contact_id) REFERENCES contacts(tenant_id, id),
  FOREIGN KEY (tenant_id, staff_id)   REFERENCES app_users(tenant_id, id)
);
CREATE INDEX calls_recent ON calls (tenant_id, branch_id, started_at DESC);

CREATE TABLE message_templates (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenants(id),
  name        text NOT NULL,
  language    text NOT NULL,
  category    text NOT NULL CHECK (category IN ('utility','marketing','authentication')),
  body        text NOT NULL,
  meta_status text NOT NULL DEFAULT 'draft' CHECK (meta_status IN ('draft','pending','approved','rejected')),
  UNIQUE (tenant_id, id),
  UNIQUE (tenant_id, name, language)
);

CREATE TABLE messages (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id           uuid NOT NULL,
  lead_id             uuid,
  contact_id          uuid NOT NULL,
  template_id         uuid,
  channel             text NOT NULL DEFAULT 'whatsapp' CHECK (channel IN ('whatsapp','sms','email')),
  direction           text NOT NULL CHECK (direction IN ('in','out')),
  sender_type         text NOT NULL CHECK (sender_type IN ('patient','user','ai','system')),
  body                text,
  provider_message_id text UNIQUE,
  status              text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','delivered','read','failed','received')),
  error               text,
  created_at          timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, lead_id)     REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, contact_id)  REFERENCES contacts(tenant_id, id),
  FOREIGN KEY (tenant_id, template_id) REFERENCES message_templates(tenant_id, id)
);
CREATE INDEX messages_thread ON messages (tenant_id, contact_id, created_at);

CREATE TABLE consents (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  contact_id   uuid NOT NULL,
  channel      text NOT NULL CHECK (channel IN ('call','whatsapp','sms','email','all')),
  purpose      text NOT NULL CHECK (purpose IN ('care','marketing','recording')),
  granted      boolean NOT NULL,
  recorded_via text NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, contact_id) REFERENCES contacts(tenant_id, id)
);

-- ---------- doctors, slots, appointments ----------
CREATE TABLE doctors (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id  uuid NOT NULL REFERENCES tenants(id),
  user_id    uuid,
  name       text NOT NULL,
  speciality text,
  is_active  boolean NOT NULL DEFAULT true,
  FOREIGN KEY (tenant_id, user_id) REFERENCES app_users(tenant_id, id),
  UNIQUE (tenant_id, id)
);

CREATE TABLE doctor_fees (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL,
  doctor_id uuid NOT NULL,
  kind      text NOT NULL CHECK (kind IN ('op','online','ip_review')),
  currency  char(3) NOT NULL,
  amount    numeric(12,2) NOT NULL CHECK (amount >= 0),
  FOREIGN KEY (tenant_id, doctor_id) REFERENCES doctors(tenant_id, id),
  UNIQUE (doctor_id, kind, currency)
);

CREATE TABLE doctor_schedules (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  doctor_id    uuid NOT NULL,
  branch_id    uuid NOT NULL,
  kind         text NOT NULL CHECK (kind IN ('op','online')),
  day_of_week  smallint NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
  starts       time NOT NULL,
  ends         time NOT NULL,
  slot_minutes smallint NOT NULL CHECK (slot_minutes > 0),
  capacity     smallint NOT NULL DEFAULT 1 CHECK (capacity > 0),
  valid_from   date NOT NULL DEFAULT current_date,
  valid_to     date,
  CHECK (ends > starts),
  FOREIGN KEY (tenant_id, doctor_id) REFERENCES doctors(tenant_id, id),
  FOREIGN KEY (tenant_id, branch_id) REFERENCES branches(tenant_id, id)
);

CREATE TABLE doctor_leaves (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL,
  doctor_id   uuid NOT NULL,
  starts_at   timestamptz NOT NULL,
  ends_at     timestamptz NOT NULL,
  status      text NOT NULL DEFAULT 'requested' CHECK (status IN ('requested','approved','rejected')),
  approved_by uuid,
  CHECK (ends_at > starts_at),
  FOREIGN KEY (tenant_id, doctor_id)   REFERENCES doctors(tenant_id, id),
  FOREIGN KEY (tenant_id, approved_by) REFERENCES app_users(tenant_id, id)
);

CREATE TABLE appointments (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL,
  branch_id       uuid NOT NULL,
  doctor_id       uuid NOT NULL,
  lead_id         uuid NOT NULL,
  patient_id      uuid,
  kind            text NOT NULL CHECK (kind IN ('op','online','ip_review')),
  starts_at       timestamptz NOT NULL,
  ends_at         timestamptz NOT NULL,
  seat            smallint NOT NULL DEFAULT 1 CHECK (seat > 0),  -- 1..capacity of the slot
  status          text NOT NULL DEFAULT 'held' CHECK (status IN ('held','confirmed','checked_in','completed','no_show','cancelled','expired')),
  hold_expires_at timestamptz,
  cancel_reason   text,
  booked_via      text NOT NULL CHECK (booked_via IN ('ai_call','staff','whatsapp','patient_page')),
  created_at      timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_at > starts_at),
  CHECK (status <> 'held' OR hold_expires_at IS NOT NULL),
  CHECK (status <> 'cancelled' OR cancel_reason IS NOT NULL),
  FOREIGN KEY (tenant_id, branch_id)  REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, doctor_id)  REFERENCES doctors(tenant_id, id),
  FOREIGN KEY (tenant_id, lead_id)    REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, patient_id) REFERENCES patients(tenant_id, id),
  UNIQUE (tenant_id, id),
  -- The database, not the application, prevents double booking.
  CONSTRAINT no_double_booking EXCLUDE USING gist (
    doctor_id WITH =, seat WITH =, tstzrange(starts_at, ends_at) WITH &&
  ) WHERE (status IN ('held','confirmed','checked_in','completed'))
);
CREATE INDEX appointments_day ON appointments (tenant_id, branch_id, starts_at);

CREATE TABLE payments (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id          uuid NOT NULL,
  appointment_id     uuid NOT NULL,
  gateway            text NOT NULL CHECK (gateway IN ('razorpay','paypal','offline')),
  gateway_link_id    text,
  gateway_payment_id text,
  amount             numeric(12,2) NOT NULL CHECK (amount > 0),
  currency           char(3) NOT NULL,
  status             text NOT NULL DEFAULT 'created' CHECK (status IN ('created','paid','expired','failed','refund_requested','refunded')),
  expires_at         timestamptz,
  paid_at            timestamptz,
  note               text,
  refund_approved_by uuid,
  FOREIGN KEY (tenant_id, appointment_id)     REFERENCES appointments(tenant_id, id),
  FOREIGN KEY (tenant_id, refund_approved_by) REFERENCES app_users(tenant_id, id),
  CHECK (gateway <> 'offline' OR note IS NOT NULL),
  CHECK (status <> 'refunded' OR refund_approved_by IS NOT NULL),
  UNIQUE (gateway, gateway_link_id),
  UNIQUE (gateway, gateway_payment_id)
);

CREATE TABLE consultations (
  appointment_id uuid PRIMARY KEY,
  tenant_id      uuid NOT NULL,
  provider       text NOT NULL CHECK (provider IN ('google_meet','zoom')),
  join_url       text NOT NULL,
  external_id    text,
  FOREIGN KEY (tenant_id, appointment_id) REFERENCES appointments(tenant_id, id)
);

-- ---------- care follow-through ----------
CREATE TABLE documents (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id  uuid NOT NULL,
  lead_id    uuid NOT NULL,
  file_key   text NOT NULL,
  mime       text NOT NULL,
  size_bytes integer NOT NULL CHECK (size_bytes BETWEEN 1 AND 10485760),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, lead_id) REFERENCES leads(tenant_id, id)
);

CREATE TABLE patient_links (
  id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id  uuid NOT NULL,
  lead_id    uuid NOT NULL,
  purpose    text NOT NULL CHECK (purpose IN ('upload','payment','manage_booking','opt_out')),
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at    timestamptz,
  FOREIGN KEY (tenant_id, lead_id) REFERENCES leads(tenant_id, id)
);

CREATE TABLE admission_enquiries (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL,
  lead_id         uuid NOT NULL,
  doctor_id       uuid,
  stage           text NOT NULL DEFAULT 'enquiry' CHECK (stage IN ('enquiry','doctor_review','estimate_shared','date_fixed','admitted','dropped')),
  suitability     text,
  estimate_amount numeric(12,2),
  planned_date    date,
  drop_reason     text,
  CHECK (stage <> 'dropped' OR drop_reason IS NOT NULL),
  FOREIGN KEY (tenant_id, lead_id)   REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, doctor_id) REFERENCES doctors(tenant_id, id),
  UNIQUE (lead_id)
);

CREATE TABLE follow_ups (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL,
  lead_id     uuid NOT NULL,
  patient_id  uuid,
  doctor_id   uuid NOT NULL,
  review_on   date NOT NULL,
  instruction text,
  status      text NOT NULL DEFAULT 'due' CHECK (status IN ('due','booked','done','closed')),
  FOREIGN KEY (tenant_id, lead_id)    REFERENCES leads(tenant_id, id),
  FOREIGN KEY (tenant_id, patient_id) REFERENCES patients(tenant_id, id),
  FOREIGN KEY (tenant_id, doctor_id)  REFERENCES doctors(tenant_id, id)
);

CREATE TABLE feedback (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id      uuid NOT NULL,
  appointment_id uuid NOT NULL UNIQUE,
  rating         smallint CHECK (rating BETWEEN 1 AND 5),
  comment        text,
  channel        text NOT NULL CHECK (channel IN ('whatsapp','ai_call','staff')),
  resolved_at    timestamptz,
  resolution     text,
  created_at     timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, appointment_id) REFERENCES appointments(tenant_id, id)
);

-- ---------- AI receptionist ----------
CREATE TABLE voices (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL REFERENCES tenants(id),
  name              text NOT NULL,
  kind              text NOT NULL CHECK (kind IN ('library','instant_clone','professional_clone')),
  provider_voice_id text,
  languages         text[] NOT NULL DEFAULT '{ml,en}',
  status            text NOT NULL DEFAULT 'cloning' CHECK (status IN ('cloning','needs_verification','ready','failed','revoked')),
  is_default        boolean NOT NULL DEFAULT false,
  UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX one_default_voice ON voices (tenant_id) WHERE is_default;

CREATE TABLE voice_consents (
  id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id            uuid NOT NULL,
  voice_id             uuid NOT NULL,
  owner_name           text NOT NULL,
  owner_contact        text NOT NULL,
  statement_text       text NOT NULL,
  proof_key            text NOT NULL,                -- signed form or recorded statement
  signed_at            timestamptz NOT NULL,
  provider_verified_at timestamptz,
  revoked_at           timestamptz,
  FOREIGN KEY (tenant_id, voice_id) REFERENCES voices(tenant_id, id)
);

CREATE TABLE voice_assignments (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL,
  branch_id    uuid NOT NULL,
  voice_id     uuid NOT NULL,
  activated_by uuid NOT NULL,
  activated_at timestamptz NOT NULL DEFAULT now(),
  ended_at     timestamptz,                         -- history is kept
  FOREIGN KEY (tenant_id, branch_id)    REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, voice_id)     REFERENCES voices(tenant_id, id),
  FOREIGN KEY (tenant_id, activated_by) REFERENCES app_users(tenant_id, id)
);
-- one active voice per branch; "active" lives here, not in voices.status
CREATE UNIQUE INDEX one_live_voice ON voice_assignments (branch_id) WHERE ended_at IS NULL;

CREATE TABLE agent_configs (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL,
  branch_id         uuid NOT NULL,
  version           integer NOT NULL,
  status            text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','archived')),
  settings          jsonb NOT NULL,
  provider_agent_id text,
  published_by      uuid,
  published_at      timestamptz,
  FOREIGN KEY (tenant_id, branch_id)    REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, published_by) REFERENCES app_users(tenant_id, id),
  UNIQUE (branch_id, version)
);
CREATE UNIQUE INDEX one_published_config ON agent_configs (branch_id) WHERE status = 'published';

CREATE TABLE kb_documents (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id       uuid NOT NULL REFERENCES tenants(id),
  branch_id       uuid,
  title           text NOT NULL,
  language        text NOT NULL,
  body            text,
  file_key        text,
  medical         boolean NOT NULL DEFAULT false,
  status          text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','in_review','published','archived')),
  reviewed_by     uuid,
  published_by    uuid,
  provider_doc_id text,
  updated_at      timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, branch_id)    REFERENCES branches(tenant_id, id),
  FOREIGN KEY (tenant_id, reviewed_by)  REFERENCES app_users(tenant_id, id),
  FOREIGN KEY (tenant_id, published_by) REFERENCES app_users(tenant_id, id),
  CHECK (status <> 'published' OR published_by IS NOT NULL),
  CHECK (NOT (medical AND status = 'published') OR reviewed_by IS NOT NULL)
);

CREATE TABLE call_routing_rules (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id          uuid NOT NULL,
  branch_id          uuid NOT NULL,
  day_of_week        smallint NOT NULL CHECK (day_of_week BETWEEN 0 AND 6),
  starts             time NOT NULL,
  ends               time NOT NULL,
  mode               text NOT NULL CHECK (mode IN ('ai_first','staff_first','after_hours','staff_only')),
  ring_seconds       smallint NOT NULL DEFAULT 20,
  front_desk_numbers text[] NOT NULL DEFAULT '{}',
  CHECK (ends > starts),
  CHECK (mode = 'ai_first' OR cardinality(front_desk_numbers) > 0),
  FOREIGN KEY (tenant_id, branch_id) REFERENCES branches(tenant_id, id)
);

-- ---------- automation, integrations, audit, usage ----------
CREATE TABLE automation_rules (
  id        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  name      text NOT NULL,
  trigger   text NOT NULL,
  filters   jsonb NOT NULL DEFAULT '{}',
  steps     jsonb NOT NULL,
  enabled   boolean NOT NULL DEFAULT true
);

CREATE TABLE integrations (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id         uuid NOT NULL REFERENCES tenants(id),
  branch_id         uuid,
  provider          text NOT NULL,
  status            text NOT NULL DEFAULT 'not_connected',
  config            jsonb NOT NULL DEFAULT '{}',
  secret_ciphertext bytea,
  last_sync_at      timestamptz,
  FOREIGN KEY (tenant_id, branch_id) REFERENCES branches(tenant_id, id),
  UNIQUE NULLS NOT DISTINCT (tenant_id, branch_id, provider)
);

-- Used to work out the tenant BEFORE tenant context exists (webhooks, agent tools). No patient data.
CREATE TABLE inbound_endpoints (
  provider     text NOT NULL,
  external_key text NOT NULL,   -- dialled number, agent id, WhatsApp phone number id, lead form id
  tenant_id    uuid NOT NULL REFERENCES tenants(id),
  branch_id    uuid,
  secret_hash  text,
  PRIMARY KEY (provider, external_key),
  FOREIGN KEY (tenant_id, branch_id) REFERENCES branches(tenant_id, id)
);

CREATE TABLE webhook_events (
  provider     text NOT NULL,
  external_id  text NOT NULL,
  tenant_id    uuid REFERENCES tenants(id),
  payload      jsonb NOT NULL,
  received_at  timestamptz NOT NULL DEFAULT now(),
  processed_at timestamptz,
  error        text,
  PRIMARY KEY (provider, external_id)   -- makes replays harmless
);

CREATE TABLE audit_log (
  id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  user_id   uuid,
  action    text NOT NULL,
  entity    text NOT NULL,
  entity_id uuid,
  data      jsonb NOT NULL DEFAULT '{}',
  ip        inet,
  at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE usage_events (
  id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants(id),
  branch_id uuid,
  metric    text NOT NULL CHECK (metric IN ('ai_seconds','telephony_seconds','wa_utility','wa_marketing','storage_bytes')),
  quantity  numeric(14,2) NOT NULL,
  ref       text,
  at        timestamptz NOT NULL DEFAULT now()
);

-- ---------- lead sources and routing (added in v2) ----------
CREATE TABLE lead_sources (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenants(id),
  kind          text NOT NULL CHECK (kind IN ('meta_lead_form','website_form','whatsapp_number','tracking_number','qr_code','phone_number')),
  external_key  text NOT NULL,            -- lead form id, listing id, number, QR slug
  display_name  text NOT NULL,
  branch_id     uuid,                     -- NULL = not mapped, goes to head office queue
  default_language text NOT NULL DEFAULT 'ml' CHECK (default_language IN ('ml','en','auto')),
  owner_queue   text NOT NULL DEFAULT 'branch_front_office',
  created_at    timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, branch_id) REFERENCES branches(tenant_id, id),
  UNIQUE (tenant_id, kind, external_key)
);
CREATE INDEX lead_sources_unmapped ON lead_sources (tenant_id) WHERE branch_id IS NULL;

-- ---------- website enquiry keys (shown once; only the hash is stored) ----------
CREATE TABLE web_api_keys (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenants(id),
  label       text NOT NULL,
  key_prefix  text NOT NULL,              -- first 8 chars, for display
  key_hash    bytea NOT NULL,             -- HMAC-SHA256 of the full key
  created_at  timestamptz NOT NULL DEFAULT now(),
  revoked_at  timestamptz,
  last_used_at timestamptz
);

-- ---------- email sender verification ----------
CREATE TABLE sender_domains (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id    uuid NOT NULL REFERENCES tenants(id),
  domain       text NOT NULL,
  from_address text NOT NULL,
  spf_ok       boolean NOT NULL DEFAULT false,
  dkim_ok      boolean NOT NULL DEFAULT false,
  dmarc_ok     boolean NOT NULL DEFAULT false,
  verified_at  timestamptz,
  UNIQUE (tenant_id, domain)
);

-- ---------- provider health checks ----------
CREATE TABLE provider_health_checks (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenants(id),
  provider    text NOT NULL,
  status      text NOT NULL CHECK (status IN ('ok','warning','problem')),
  message     text,
  checked_at  timestamptz NOT NULL DEFAULT now()
);

-- ---------- notification rules ----------
CREATE TABLE notification_rules (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenants(id),
  event       text NOT NULL,
  channel     text NOT NULL CHECK (channel IN ('in_app','whatsapp','email')),
  enabled     boolean NOT NULL DEFAULT true,
  recipients  text[] NOT NULL DEFAULT '{}',
  UNIQUE (tenant_id, event, channel)
);

-- ---------- onboarding steps ----------
CREATE TABLE onboarding_steps (
  tenant_id    uuid NOT NULL REFERENCES tenants(id),
  step_key     text NOT NULL,
  done_at      timestamptz,
  done_by      uuid REFERENCES app_users(id),
  PRIMARY KEY (tenant_id, step_key)
);

-- ---------- billing ----------
CREATE TABLE plans (
  code            text PRIMARY KEY,
  name            text NOT NULL,
  monthly_fee     numeric(12,2) NOT NULL,
  included_ai_minutes integer NOT NULL,
  overage_per_minute  numeric(8,2) NOT NULL,
  max_branches    integer NOT NULL,
  max_users       integer NOT NULL
);
CREATE TABLE subscriptions (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id        uuid NOT NULL REFERENCES tenants(id),
  plan_code        text NOT NULL REFERENCES plans(code),
  provider         text NOT NULL CHECK (provider IN ('razorpay','paypal')),
  provider_ref     text NOT NULL,
  status           text NOT NULL CHECK (status IN ('active','past_due','suspended','cancelled')),
  current_period_end date NOT NULL,
  UNIQUE (provider, provider_ref)
);
CREATE TABLE invoices (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id     uuid NOT NULL REFERENCES tenants(id),
  number        text NOT NULL UNIQUE,      -- SR-YYYY-NNN, sequential per financial year
  period_start  date NOT NULL,
  period_end    date NOT NULL,
  taxable_amount numeric(12,2) NOT NULL,
  gst_rate      numeric(4,2) NOT NULL DEFAULT 18.00,
  gst_amount    numeric(12,2) NOT NULL,
  total_amount  numeric(12,2) NOT NULL,
  status        text NOT NULL CHECK (status IN ('draft','issued','paid','failed','void')),
  issued_at     timestamptz
);
CREATE TABLE payment_retries (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id   uuid NOT NULL REFERENCES tenants(id),
  invoice_id  uuid NOT NULL REFERENCES invoices(id),
  attempt     integer NOT NULL,
  due_at      timestamptz NOT NULL,
  result      text
);

-- ---------- roles and row-level security ----------
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_rw')     THEN CREATE ROLE app_rw NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_ingest') THEN CREATE ROLE app_ingest NOLOGIN; END IF;
END $$;

CREATE FUNCTION current_tenant() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT NULLIF(current_setting('app.tenant_id', true), '')::uuid $$;

DO $$
DECLARE t text;
BEGIN
  FOR t IN
    SELECT c.table_name FROM information_schema.columns c
    WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id'
      AND c.table_name NOT IN ('inbound_endpoints','webhook_events','plans')
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = current_tenant()) WITH CHECK (tenant_id = current_tenant())', t);
    EXECUTE format('GRANT SELECT, INSERT, UPDATE ON %I TO app_rw', t);
  END LOOP;
END $$;

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
CREATE POLICY own_tenant ON tenants USING (id = current_tenant()) WITH CHECK (id = current_tenant());
GRANT SELECT, UPDATE ON tenants TO app_rw;

REVOKE UPDATE ON audit_log, usage_events FROM app_rw;          -- append only
GRANT SELECT ON plans TO app_rw;
GRANT SELECT ON inbound_endpoints TO app_ingest;
GRANT SELECT, INSERT, UPDATE ON webhook_events TO app_ingest;

COMMIT;
