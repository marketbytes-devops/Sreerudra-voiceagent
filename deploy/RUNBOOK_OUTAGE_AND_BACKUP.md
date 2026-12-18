# Sreerudra AI Receptionist — Production Outage, Backup & Pilot Runbook

## 1. Provider Outage Emergency Procedure (Playbook Section 11)
1. Open **Settings > Provider health** (`/settings/provider-health`) and read the exact error message.
2. Check provider status page (Exotel / ElevenLabs / Meta Cloud API / Razorpay).
3. If patients cannot hear or reach the AI:
   - Open **AI Desk > Call handling** (`/ai/call-handling`) -> click **Pause AI** on the affected branch (`POST /api/v1/branches/{id}/ai-pause`). Calls route immediately to the verified `front_desk_phone`.
4. After the provider recovers, press **Run worker sweep** / **Re-check**, confirm status `OK`, and resume AI.
5. Verify the outage & recovery entries in **Admin > Audit log** (`/settings/audit`).

## 2. Backup & Point-in-Time Restore Drill (Build Guide Section 7 & Checkpoint 6)
- **Daily backup:**
  `docker compose -f docker-compose.prod.yml exec -T db pg_dump -U postgres -Fc sreerudra > backup_$(date +%F).dump`
- **Restore verification on staging DB:**
  1. `pg_restore -U postgres -d sreerudra_verify backup_YYYY-MM-DD.dump`
  2. Compare row counts on `tenants`, `branches`, `leads`, `appointments`, `calls`, `payments`, and `invoices`.
- **Database Rollback Rule:** Never edit an old migration. Write a new forward-only migration SQL script in `backend/migrations/`.

## 3. Sprint 0 & Pre-Go-Live Checklist (`03_Handover_note` + `06_Provider_Setup_Playbook`)
- [ ] **Brand-new ElevenLabs account & API key** created (old v1 demo keys revoked).
- [ ] **8 kHz Malayalam ASR & cloned voice test** verified on live Exotel call (`eleven_v4_turbo`, `stability=0.90`, `similarity_boost=0.85`).
- [ ] **Exotel Voicebot applet** + TRAI auto-dialed/synthetic voice number series declaration completed.
- [ ] **Meta Business Verification + Tech Provider Embedded Signup + App Review** (`whatsapp_business_management`, `whatsapp_business_messaging`, `leads_retrieval`) approved.
- [ ] **Email DNS** (`SPF`, `DKIM`, `DMARC`) verified (`OK`).
- [ ] **100-call voice evaluation suite** passed (`backend/tests/test_phase5_voice_eval.py`).
- [ ] **9-step Hospital Onboarding Wizard** (`/platform/onboarding`) completed before hitting **Go Live**.
