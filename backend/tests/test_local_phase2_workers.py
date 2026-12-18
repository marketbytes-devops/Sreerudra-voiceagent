from datetime import datetime, timedelta, timezone

from app.core.database import get_connection
from app.modules.leads.router import suggest_lead_priority
from app.workers.scheduler import (
    run_appointment_reminders,
    run_daily_management_summary,
    run_feedback_followup,
    run_sla_escalation_sweep,
    run_treatment_review_reminders,
)


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_local_phase2_workers_reminders_feedback_escalations_and_metering(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    # Insert tomorrow confirmed appointment for Ramesh (lead-1002), pending treatment follow-up, untouched hot lead
    conn = get_connection()
    ist_tomorrow = (datetime.now(timezone.utc) + timedelta(minutes=330) + timedelta(days=1)).strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, date, time_label, mode, status) VALUES ('apt-rem-t2', 'ten-sreerudra', 'br-alappuzha', 'doc-amritha', 'lead-1002', 'Ramesh Nair', ?, '15:00', 'in_person', 'confirmed')",
        (ist_tomorrow,),
    )
    conn.execute(
        "INSERT INTO appointments (id, tenant_id, branch_id, doctor_id, lead_id, patient_name, date, time_label, mode, status) VALUES ('apt-fb-t2', 'ten-sreerudra', 'br-alappuzha', 'doc-amritha', 'lead-1003', 'Mathew Thomas', '2026-12-10', '11:00', 'in_person', 'completed')",
    )
    conn.commit()
    conn.close()

    sweep = client.post("/api/v1/workers/run-sweep", headers=mh, json={"enqueue_redis": False})
    assert sweep.status_code == 200, sweep.text
    sdata = sweep.json()
    assert sdata["reminders"]["reminders_sent"] >= 1
    assert sdata["treatment_reviews"]["reminded_count"] >= 1
    assert sdata["feedback_followup"]["whatsapp_invited"] >= 1
    assert sdata["escalations"]["escalated_count"] >= 1
    assert sdata["daily_summary"]["total_leads"] >= 6

    # Verify second feedback sweep creates AI fallback task
    conn = get_connection()
    fb2 = run_feedback_followup(conn)
    conn.commit()
    conn.close()
    assert fb2["ai_call_fallbacks"] >= 1

    # Verify post-call + outbound WhatsApp auto-record usage_events
    before_billing = client.get("/api/v1/billing", headers=mh).json()["meters"]
    client.post(
        "/hooks/elevenlabs/post-call",
        json={"provider_conversation_id": "conv-meter-1", "caller_phone": "+919847055111", "duration_sec": 120},
    )
    client.post("/api/v1/conversations/conv-1002/messages", headers=mh, json={"body": "Follow-up message", "automated": False})
    after_billing = client.get("/api/v1/billing", headers=mh).json()["meters"]
    assert after_billing["ai_minutes"]["used"] >= before_billing["ai_minutes"]["used"] + 2
    assert after_billing["whatsapp_messages"]["used"] >= before_billing["whatsapp_messages"]["used"] + 1


def test_local_phase2_ai_priority_and_password_reset(client):
    assert suggest_lead_priority("Severe knee pain, book tomorrow", "meta_lead_ad") == "hot"
    assert suggest_lead_priority("Kochi branch opening soon general enquiry", "website") == "cold"
    assert suggest_lead_priority("Asking clinic hours", "whatsapp") == "warm"

    forgot = client.post("/api/v1/auth/forgot-password", json={"email_or_phone": "devika@sreerudra.in"})
    assert forgot.status_code == 200
    assert forgot.json()["sent"] is True
    code = forgot.json()["dev_code"]

    bad_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"email_or_phone": "devika@sreerudra.in", "code": "000000", "new_password": "NewPassword@2026"},
    )
    assert bad_reset.status_code == 401

    ok_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"email_or_phone": "devika@sreerudra.in", "code": code, "new_password": "NewPassword@2026"},
    )
    assert ok_reset.status_code == 200

    # Login succeeds with new password
    new_tok = _login(client, "devika@sreerudra.in", "NewPassword@2026")
    assert len(new_tok) > 10
