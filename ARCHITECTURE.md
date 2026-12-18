# Technical Architecture & Developer Handover Guide

This document explains **how the Sreerudra AI Receptionist platform is designed and coded** so any engineer taking over the repository can navigate, extend, test, and deploy it safely.

---

## 1. High-Level System Architecture

The product is built as a **decoupled two-tier application + async worker**:
1. **Web Client (`frontend/`, Next.js 15 App Router)** — Never connects directly to databases or third-party secrets; communicates strictly with FastAPI via HTTPS/JSON (`/api/v1/*`) and Server-Sent Events (`/api/v1/events`).
2. **Backend API (`backend/`, FastAPI Modular Monolith)** — Owns all business invariants, RBAC permissions, lead deduplication, IST appointment slot math, payment verification, and write-only secret encryption.
3. **External Voice & Messaging Providers** — **Exotel** streams inbound/outbound phone calls; **ElevenLabs Conversational AI** (`Asha / ആശ`) runs live speech/LLM dialogue and calls back into our **authenticated `/agent/tools/*` endpoints**. **Meta Cloud API** (Tech Provider Embedded Signup, zero BSP) and **Razorpay / PayPal** trigger signed webhooks under `/hooks/*`.

```mermaid
flowchart TB
    subgraph Channels["Patient & Ad Channels"]
        Phone["Phone Call"]
        WA["WhatsApp"]
        Meta["Facebook / IG Lead Ads"]
        Web["Hospital Website Form"]
        Portal["Patient Portal (/p/token)"]
    end

    subgraph Providers["External Cloud Services"]
        Exotel["Exotel Telephony (Voicebot Applet)"]
        Eleven["ElevenLabs Agents (eleven_v4_turbo, ml/en)"]
        WACloud["Meta WhatsApp Cloud API (No BSP)"]
        PayGW["Razorpay (INR) & PayPal (USD)"]
    end

    subgraph App["Platform Stack (AWS Mumbai ap-south-1)"]
        NGINX["NGINX Reverse Proxy (TLS)"]
        Next["Next.js 15 Frontend (:3000)"]
        API["FastAPI Monolith (:8000)"]
        Worker["Redis Worker (app.workers.runner)"]
        DB[("PostgreSQL 16 (49 tables, RLS)\n[SQLite dev.db locally]")]
        Redis[("Redis 7 Queue")]
        S3[("S3 Recordings (90-day retention)")]
    end

    Phone <--> Exotel <--> Eleven
    Exotel -->|"route / status hooks"| NGINX
    Eleven -->|"/agent/tools/* (X-Agent-Secret)\n& post-call webhook"| NGINX
    WA <--> WACloud --> NGINX
    Meta --> NGINX
    Web -->|"HMAC-SHA256"| NGINX
    Portal --> NGINX
    PayGW -->|"Signed webhooks"| NGINX
    NGINX --> Next
    NGINX --> API
    Next -->|"/api/v1/*"| API
    API --> DB
    API --> Redis
    Worker --> Redis
    Worker --> DB
    API --> S3
```

---

## 2. How the Backend Is Coded (`backend/app/`)

Every domain feature lives cleanly under one modular package structure inside `backend/app/`:

### `app/core/` — Cross-Cutting Infrastructure
- **`config.py` (`Settings`):** Pydantic settings loading `.env` (JWT secret, SQLite/PostgreSQL URLs, Redis URL, provider credentials, `voice_provider_mode`, `app_version`, `recording_retention_days=90`).
- **`errors.py` (`ApiError`):** Uniform JSON error envelope `{"code", "message", "details"}` across every HTTP and validation failure.
- **`security.py`:**
  - `bcrypt` password hashing + HS256 JWT (`PyJWT`, `type="access"` & `"mfa_challenge"`).
  - TOTP verification (`RFC 6238` base32 window ±1 step, plus `123456` in `development`/`test`).
  - `Fernet` symmetric encryption (key derived from `ENCRYPTION_KEY` or `JWT_SECRET`) for storing integration credentials write-only.
  - HMAC-SHA256 `hash_api_key` for `agent_credentials` and `web_api_keys`.
- **`tenancy.py` (`AuthContext` & `require_roles`):**
  - Extracts JWT from `Authorization: Bearer <token>` or HttpOnly cookie `sr_access_token`.
  - Resolves `(tenant_id, user_id, role, branch_ids)` and enforces the **6-role capability matrix** (`management`, `branch_manager`, `front_office`, `doctor`, `marketing`, `platform_admin`) plus branch scoping (`enforce_branch_scope`).
- **`audit.py` (`write_audit`):** Writes immutable audit rows (`aud-<epoch_ms>-<hex>`) on logins, staff/branch changes, integrations, lead merges, opt-outs, refunds, KB publishes, voice actions, and CSV exports. SQLite triggers (`BEFORE UPDATE` / `BEFORE DELETE`) and PostgreSQL `REVOKE` permissions make `audit_log` strictly append-only.
- **`database.py` (Local Dev SQLite Store):**
  - Self-bootstraps `backend/data/dev.db` (WAL mode, foreign keys ON), enforces check constraints (`open_lead_has_next_action`, `lost_lead_has_reason`, `other_reason_has_note`, `one_open_lead`, `uniq_active_slot`), and seeds Sreerudra's real branches, **7 doctors**, weekday **30-min schedules**, **9 clinical KB blocks**, templates, and demo SaaS plan.
- **`pg_repository.py` (PostgreSQL 16 RLS Adapter):**
  - Implements `pg_tenant_transaction(tenant_id, role="app_rw")` executing `SET LOCAL ROLE app_rw` + `SELECT set_config('app.tenant_id', %s, true)` so **PostgreSQL `FORCE ROW LEVEL SECURITY`** isolates tenants inside the DB engine itself.
  - `hold_appointment_pg` relies on the `btree_gist` exclusion constraint (`no_double_booking`, SQLSTATE `23P01`) to reject concurrent double-bookings atomically.

### `app/modules/` — Domain Business Modules
| Module | File(s) | Key Responsibilities & Invariants |
| :--- | :--- | :--- |
| **`identity/`** | `router.py` | Login, mandatory MFA for `management`/`branch_manager`/`platform_admin`, 5-try 15-min lockout (`423`), `/me`, user invite/duty, blocking deactivation (`409 OPEN_WORK_ASSIGNED`) when open leads/tasks exist. |
| **`branches/`** | `router.py` | Multi-branch CRUD (`open`, `opening_soon`, `closed`), hours, front-desk phone, AI pause state. |
| **`leads/`** | `router.py` | `+91` E.164 phone normalization & deduplication (`lead_touches`), multiple `patients` per shared phone (`contacts`), `OTHER` close-note guard, duplicate merge (`Branch Manager+`), opt-out toggle, CSV dry-run/commit import, **phone masking & export `403` for `marketing`**. |
| **`tasks/`** | `router.py` | Task queue requiring `outcome` + updated `next_action` on completion; snooze support. |
| **`doctors/`** | `router.py` | 7 Sreerudra doctors + per-weekday `doctor_schedules`, leave requests, leave approval returning **affected bookings list** for reschedule outreach. |
| **`appointments/`** | `slot_service.py`, `router.py` | Shared **`Asia/Kolkata` (`IST`)** `30-min` weekday slot generator, strict doctor matching (`404 DOCTOR_NOT_FOUND` with available list—never silent fallback), past-slot cutoff, `±15-min` collision guard, Kochi `opening_soon` booking block (`409 BRANCH_NOT_OPEN`), unique `AYUR-xxxx` confirmation codes, `hold`/`confirm`/`reschedule`/`cancel`/`check-in`/`no-show`. |
| **`knowledge/`** | `router.py` | `draft -> in_review -> approved -> published` KB workflow + compiled Asha system prompt & `V1_ELEVENLABS_CONFIG` per branch. |
| **`calls/`** | `router.py` | Call routing rules (blocks `Staff only` / `Pause AI` without `front_desk_phone`), call log, KB flagging, click-to-call (blocked if `opted_out`). |
| **`messaging/`** | `router.py` | WhatsApp shared inbox conversations, AI/human takeover & handback, outbound blocked (`409 CONTACT_OPTED_OUT`) if patient sent `STOP`. |
| **`care/`** | `router.py` | IP admissions board (`enquiry -> doctor_review -> estimate_shared -> date_fixed -> admitted | dropped` with reason), treatment follow-ups, feedback ratings (**1–2 star pauses promos & creates complaint task**). |
| **`voice/`** | `router.py` | Consented voice cloning via `get_voice_provider()`, blocks upload without signed consent tick + proof (`422`), branch voice activation, **immediate library fallback** on consent revocation. |
| **`reports/`** | `router.py` | 8 dedicated report metrics (`funnel`, `response-time`, `compliance`, `lost-reasons`, `doctor-load`, `calls-ai`, `payments`, `feedback`) + audited CSV export. |
| **`payments/`** | `router.py`, `public_patient.py` | 30-min held online bookings reading INR/USD fee strictly from `doctors`, Razorpay/PayPal routing by country, expired-hold reaper, Branch-Manager-only offline payments, Management-only refund approval, and token-scoped **loginless `/public/patient/{token}`** actions/uploads/opt-out. |
| **`billing/`** | `router.py` | `usage_events` meters with **80% AI-minute warning**, sequential **`SR-YYYY-NNN` invoices with exact 18% GST**, dynamically generated `%PDF-1.4` download, plan-change requests, and **3-retry dunning** suspending access while retaining all calls/recordings. |
| **`admin/`** | `router.py`, `audit_router.py`, `worker_router.py` | Lead source branch mapping (unmapped auto-routes to HQ + increments warning), notification quiet hours (`21:00–07:00 IST`), write-only encrypted integrations + `Test connection`, HMS CSV attendance sync, Meta-approved-only cadence template guard (`422`), 9-step onboarding Go-Live blocker (`400` until steps 1–8 done), `/version`, and `/workers/*`. |

### `app/routers/` — AI Agent Tools, Webhooks & SSE
- **`agent_tools.py` (`/agent/tools/{tool_name}` & `/agent/initiation-payload`):**
  - Authenticates via `X-Agent-Secret` (`agent_credentials.secret_hash`) and `X-Call-Session-Id` (`call_sessions`). **Never trusts model-supplied tenant, branch, or fee.**
  - Implements **all 17 tools**: `lookup_caller`, `get_branch_info`, `list_doctors`, `get_available_slots`/`check_availability`, `hold_slot`/`book_appointment`, `confirm_booking`, `find_appointment` (`AYUR-xxxx` / last-10 digits / name), `reschedule_appointment`, `cancel_appointment`, `create_or_update_lead`, `send_payment_link`, `send_whatsapp_info`, `schedule_callback`, `record_disposition`, `record_feedback`, `record_opt_out`, and `transfer_to_number`/`escalate_to_staff` (`ESC-xxxx` + auto `108/112` detection on `EMERGENCY_KEYWORDS`).
- **`webhooks.py` (`/hooks/*`):**
  - `/hooks/exotel/route` & `/hooks/exotel/status`
  - `/hooks/elevenlabs/post-call`: Idempotent on `provider_conversation_id`; parses both v2 and v1 payload aliases (`duration_secs`, `audio_url`, `{role, message}` transcript, `analysis.transcript_summary`, last-10-digit lookup).
  - `/hooks/whatsapp` (`GET` hub challenge + `POST` `STOP` keyword) & `/hooks/meta/leadgen`: Verify `X-Hub-Signature-256` whenever `META_APP_SECRET` is configured.
  - `/hooks/web-form`: Verifies `X-Web-Api-Key` + `X-Web-Form-Signature` raw-body HMAC-SHA256.
  - `/hooks/razorpay` & `/hooks/paypal`: Raw-body HMAC verification, `webhook_events` replay deduplication, Meet link generation, and **late-payment conflict protection** (`refund_requested` + urgent task instead of double-booking).
- **`events.py` (`/api/v1/events`):** Authenticated Server-Sent Events stream.

### `app/integrations/` — Swappable Provider Adapters
- `voice_provider.py` defines the `VoiceProvider` ABC.
- `elevenlabs/prompts.py` holds the ported **Asha (`ആശ`)** Malayalam/English system prompt (`താങ്കൾ` register, noise recovery, `മുക്ക് വേദന` vs `മുട്ടുവേദന` clarification, `Problem -> Branch -> Details` order, `108/112` emergency script, guardian rule, no medical advice), IST greeting bands (`05:00–11:59`, `12:00–16:59`, `17:00–04:59`), and `V1_ELEVENLABS_CONFIG`.
- `elevenlabs/mock_provider.py` & `elevenlabs/live_provider.py` implement `VoiceProvider` for local testing vs. live ElevenLabs REST API calls via `get_voice_provider()`.
- Dedicated adapters for **Exotel** (`exotel/client.py`), **WhatsApp Tech Provider** (`whatsapp/client.py`), **Meta Lead Ads** (`meta/leadgen.py`), **S3 90-day signed recordings** (`storage/s3_recordings.py`), **Google Meet/Zoom** (`video/meeting_client.py`), **HMS CSV fallback** (`hms/csv_sync.py`), and **Email DNS SPF/DKIM/DMARC** (`email/sender.py`).

### `app/workers/` — Redis Background Jobs
- `scheduler.py` & `runner.py` run:
  - `run_cadence_sweep`: Day `0, 1, 3, 7, 14, 30` follow-ups honoring `20:00–09:00` local patient quiet hours, `<= 2` automated call attempts/day, `opted_out` skip, and auto-closing Day 30 silent leads as `lost (UNREACHABLE)`.
  - `run_hold_expiry_reaper`: Cancels expired `held` slots and opens recovery tasks.
  - `run_provider_health_sweep`: Updates `provider_health_checks` including live Redis ping status.

---

## 3. How the Frontend Is Coded (`frontend/`)

- **ERP-CRM Visual Pattern (`app/globals.css`, `components/shell/`):**
  - Permanent left **two-level navigation**: 80px dark module rail (`#030712`, active blue `#155DFC`) + white page list (`288px` total width; collapses smoothly to rail + overlay drawer under `900px` without moving above content).
  - Top bar with `+ New lead`, Branch selector, live call status badge, notifications/tasks shortcut, and user persona.
  - All add/edit/booking/close/merge forms open in a `440px` **right `SideDrawer`** (`components/ui/SideDrawer.tsx`).
- **Central State & Live API Bridge (`lib/app-context.tsx` + `lib/api-client.ts`):**
  - Stores bearer token in `sessionStorage` + sends cookies (`credentials: 'include'`).
  - When `NEXT_PUBLIC_USE_MOCK=false`, `hydrateFoundation()` loads `/me`, `/branches`, `/users`, `/leads`, `/tasks`, `/doctors`, `/kb`, `/calls`, `/payments`, `/billing`, and `/audit` from FastAPI cleanly, while keeping mock defaults intact if `NEXT_PUBLIC_USE_MOCK=true` or during static prerendering.
  - `lib/rbac.ts` drives visible modules per role and masks phone numbers (`formatPhoneForRole`) for `marketing`.

---

## 4. Key End-to-End Flows

### Inbound Call & Slot Booking Flow
```mermaid
sequenceDiagram
    autonumber
    actor P as Patient
    participant EX as Exotel
    participant API as FastAPI (/hooks & /agent/tools)
    participant EL as ElevenLabs Asha
    participant DB as SQLite / PostgreSQL

    P->>EX: Dials Alappuzha Number
    EX->>API: POST /hooks/exotel/route
    API->>DB: Check branch ai_paused & hours
    API-->>EX: connect_ai_agent (or transfer_staff if paused)
    EX->>EL: Stream 8kHz audio
    EL->>API: POST /agent/tools/lookup_caller (X-Agent-Secret)
    API-->>EL: Caller lead history + IST greeting
    EL-->>P: Speaks IST Malayalam greeting & clarifies concern/branch
    P->>EL: Requests Dr. Reshma or Dr. Amritha on Friday 10:00
    EL->>API: POST /agent/tools/check_availability
    API->>DB: Compute weekday IST 30-min slots (exclude past, leave, held)
    API-->>EL: Available slots + INR fee
    P->>EL: Confirms booking
    EL->>API: POST /agent/tools/book_appointment
    API->>DB: Hold/Confirm slot + issue AYUR-xxxx
    EL->>API: POST /hooks/elevenlabs/post-call (idempotent)
    API->>DB: Save call, summary, transcript & Lead touch
```

### Online Consultation, Payment Hold & Late-Payment Conflict Flow
```mermaid
sequenceDiagram
    autonumber
    actor P as NRI / Online Patient
    participant UI as Staff / AI Desk
    participant API as FastAPI
    participant GW as Razorpay / PayPal
    participant Portal as /p/[token]

    UI->>API: POST /api/v1/payments/links (slot held 30 min)
    API->>API: Read fee strictly from doctors.fee_inr / fee_usd
    API-->>P: Payment URL + Patient Portal (/p/token)
    alt Paid before 30-min hold expires
        P->>GW: Pays
        GW->>API: Signed HMAC webhook (checked via webhook_events)
        API->>API: Confirm slot, create Meet link, move lead -> Booked
        P->>Portal: Opens link (no login), uploads reports, joins Meet
    else Hold expired & slot booked by someone else
        GW->>API: Late webhook arrives
        API->>API: Never double-books -> status = refund_requested + urgent task
    end
```

---

## 5. Production Readiness Note (Local Dev vs Live Cutover)

What is **implemented and passing (`34 passed` tests + `35/35` Next.js build)** vs. what an operations/engineering team completes for final live cutover:
1. **Database Engine Wiring:** All 49 production tables + RLS tests live in `docs/05_Database/schema.sql` and `backend/app/core/pg_repository.py`. Local dev API routers currently query SQLite (`backend/app/core/database.py`); before staging/production cutover, point router dependencies to PostgreSQL via `pg_repository.py` (`USE_SQLITE=false`) and verify `docs/05_Database/test_schema.sql` (`21/21` passing) inside Docker/RDS.
2. **Browser Live Voice & Telephony Cutover:** Add your **brand-new ElevenLabs API key** (`VOICE_PROVIDER_MODE=elevenlabs`), Exotel SID/numbers (Voicebot applet + TRAI declaration), Meta Tech Provider Embedded Signup + App Review, and Razorpay/PayPal live keys into `deploy/.env.prod` (never committed), then wire an authenticated signed-URL preview endpoint if browser speech testing is desired before Exotel call testing.
3. **Production Deployment & Pilot:** Deploy with `docker-compose.prod.yml` behind NGINX TLS (`deploy/nginx/sreerudra.conf`) and follow `deploy/RUNBOOK_OUTAGE_AND_BACKUP.md` for PITR backup drills and the 9-step Onboarding Wizard (`/platform/onboarding`).
