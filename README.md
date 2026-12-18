# Sreerudra AI Receptionist SaaS Platform

Multi-tenant **AI Voice Receptionist & Lead Management SaaS** (`Platform → Hospital (Tenant) → Branch → User`) built for **Sreerudra Ayurveda Multispeciality Hospital & Research Centre** (Alappuzha HQ, Thiruvananthapuram, and Kochi *opening soon*).

For full technical internals, diagrams, security rules, and data flows, read **[`ARCHITECTURE.md`](./ARCHITECTURE.md)**.

---

## Tech Stack

| Layer | Technology | Notes |
| :--- | :--- | :--- |
| **Frontend (`frontend/`)** | **Next.js 15** (App Router), **React 19**, **TypeScript 5.8**, **Tailwind CSS v4**, `lucide-react` | 35 routes (`P01`–`P34`, loginless `/p/[token]`, `/calls/live`, `/reports/[slug]`), Poppins font, 6-role RBAC |
| **Backend (`backend/`)** | **Python 3.12**, **FastAPI**, **Pydantic v2**, `uvicorn`, `httpx`, `cryptography`, `pyjwt`, `bcrypt` | Modular monolith with `/api/v1/*`, `/agent/tools/*`, `/hooks/*`, `/events` |
| **Database** | **SQLite** (`backend/data/dev.db` local dev) → **PostgreSQL 16** (`docs/05_Database/schema.sql`, 49 tables, `FORCE ROW LEVEL SECURITY`, `btree_gist`) | `psycopg 3` RLS repository ready in `backend/app/core/pg_repository.py` |
| **Workers / Queue** | **Redis 7** (`redis-py`) | Day 0/1/3/7/14/30 cadences (`20:00–09:00` quiet hours), hold expiry reaper, 5-min health checks |
| **Voice & Telephony** | **ElevenLabs Agents** (`eleven_v4_turbo`) + **Exotel** Voicebot | Swappable `VoiceProvider` interface (`MockVoiceProvider` locally / `ElevenLabsVoiceProvider` live) |
| **Messaging & Leads** | **Meta WhatsApp Cloud API** (Tech Provider Embedded Signup, **no BSP**), **Meta Lead Ads**, HMAC Website Forms | Unapproved WhatsApp templates blocked in cadences; immediate `STOP` opt-out |
| **Payments & Billing** | **Razorpay** (`INR`), **PayPal** (`USD`), Google Meet / Zoom, **18% GST SaaS Invoices** (`SR-YYYY-NNN`) | Fees read strictly from DB; raw-body HMAC webhooks + `webhook_events` idempotency |
| **Storage & Hosting** | **AWS Mumbai (`ap-south-1`)** S3 (90-day audio retention), Docker Compose, NGINX | Production config in `docker-compose.prod.yml` & `deploy/` |

---

## Repository Structure

```text
E:\sreerudra-receptionist\
├── frontend\                  # Next.js 15 staff dashboard + loginless patient portal (/p/[token])
│   ├── app\                   # 35 App Router pages (leads, calls, appointments, ai/*, reports/*, settings/*, platform/*)
│   ├── components\            # Shared ERP shell (Sidebar, Topbar, SideDrawer, BookingDrawer, ReportView, etc.)
│   ├── lib\                   # api-client.ts, app-context.tsx, rbac.ts, types.ts, mock-data.ts
│   └── Dockerfile
├── backend\                   # FastAPI modular monolith + background workers + pytest suite
│   ├── app\
│   │   ├── main.py            # App entrypoint, CORS, exception handlers, router registration
│   │   ├── core\              # config.py, security.py, tenancy.py, audit.py, database.py, pg_repository.py, errors.py
│   │   ├── modules\           # identity, branches, leads, tasks, doctors, appointments, knowledge, calls, messaging, care, voice, reports, payments, billing, admin
│   │   ├── routers\           # agent_tools.py (17 AI tools), webhooks.py, events.py (SSE)
│   │   ├── integrations\      # VoiceProvider ABC, ElevenLabs (prompts.py + mock/live), Exotel, Meta/WhatsApp, Razorpay/PayPal, S3, Video, Email, HMS
│   │   └── workers\           # scheduler.py, runner.py
│   ├── migrations\            # setup_phase4_postgres.ps1
│   ├── tests\                 # test_health, test_phase2a..2d, test_phase3, test_phase4, test_phase5_providers, test_phase5_voice_eval (100-call suite)
│   └── Dockerfile
├── deploy\                    # nginx/sreerudra.conf, .env.prod.example, RUNBOOK_OUTAGE_AND_BACKUP.md
├── docs\                      # Complete reference PDFs (00–07), PostgreSQL schema.sql, test_schema.sql, prototype source
├── docker-compose.yml         # Local Postgres 16 + Redis 7 containers
└── docker-compose.prod.yml    # Production multi-container stack
```

---

## Quick Local Setup (Without Docker)

### 1. Start the FastAPI Backend (`http://localhost:8000`)
```powershell
cd E:\sreerudra-receptionist\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- Creates and seeds `backend/data/dev.db` automatically on startup (`Alappuzha HQ`, `Thiruvananthapuram`, `Kochi opening_soon`, 7 Sreerudra doctors + weekday 30-min schedules, 9 clinical Knowledge Base blocks, sample leads/payments/invoices).
- Swagger API Explorer: **`http://localhost:8000/docs`**
- Health Check: **`http://localhost:8000/health`** → `{"status":"ok"}`

### 2. Start the Next.js Frontend (`http://localhost:3000`)
```powershell
cd E:\sreerudra-receptionist\frontend
npm run dev
```
- Reads `frontend/.env.local` (`NEXT_PUBLIC_USE_MOCK=false`, `NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1`).
- Open **`http://localhost:3000/login`**

### Seeded Local Dev Accounts
*(Password for all seeded dev accounts: `Sreerudra@2026`)*

| Email | Role | Branch Scope | Local 2FA Code |
| :--- | :--- | :--- | :--- |
| `mgmt@sreerudra.in` | `management` | All branches | `123456` |
| `meera@sreerudra.in` | `branch_manager` | Alappuzha (HQ) | `123456` |
| `devika@sreerudra.in` | `front_office` | Alappuzha (HQ) | *Not required* |
| `amritha@sreerudra.in` | `doctor` | Alappuzha (HQ) | *Not required* |
| `kiran@sreerudra.in` | `marketing` | All (phones masked) | *Not required* |
| `support@marketbytes.in` | `platform_admin` | Platform (`P29`, `P33`) | `123456` |

---

## Running Tests

```powershell
# Frontend typecheck + production build (35 routes)
cd E:\sreerudra-receptionist\frontend
npm run typecheck
npm run build

# Backend unit, integration, and 100-call AI evaluation suite
cd E:\sreerudra-receptionist\backend
.\.venv\Scripts\python.exe -m pytest -v
```

### PostgreSQL 16 (`schema.sql`) & Redis 7 Setup (Requires Docker Desktop Running)
```powershell
E:\sreerudra-receptionist\backend\migrations\setup_phase4_postgres.ps1
cd E:\sreerudra-receptionist\backend
.\.venv\Scripts\python.exe -m pytest tests\test_phase4.py -v
```

---

## Companion Documentation
- **[`ARCHITECTURE.md`](./ARCHITECTURE.md)** — Detailed architecture, how every module is coded, security rules, and system flows.
- **[`deploy/RUNBOOK_OUTAGE_AND_BACKUP.md`](./deploy/RUNBOOK_OUTAGE_AND_BACKUP.md)** — Outage handling, `Pause AI` emergency switch, `pg_dump`/restore drills, and Sprint 0 go-live checklist.
- **`docs/`** — Reference blueprint PDFs (`00`–`07`), `docs/05_Database/schema.sql`, and `docs/05_Database/test_schema.sql`.
