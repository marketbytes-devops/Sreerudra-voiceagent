from datetime import datetime, timedelta

from app.core.database import get_connection
from app.integrations.elevenlabs.prompts import (
    IST,
    V1_ELEVENLABS_CONFIG,
    build_conversation_initiation_payload,
    build_receptionist_system_prompt,
    get_ist_time_greeting,
)
from app.modules.appointments.slot_service import compute_slots_for_date


def _next_weekday(target_wd: int) -> str:
    today = datetime.now(IST).date()
    days_ahead = (target_wd - today.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    return (today + timedelta(days=days_ahead)).strftime("%Y-%m-%d")


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_ist_greeting_bands_and_initiation_payload(client):
    morning = get_ist_time_greeting(datetime(2026, 12, 10, 8, 15, tzinfo=IST))
    afternoon = get_ist_time_greeting(datetime(2026, 12, 10, 14, 30, tzinfo=IST))
    evening = get_ist_time_greeting(datetime(2026, 12, 10, 21, 5, tzinfo=IST))

    assert morning["time_period"] == "morning"
    assert morning["time_greeting_ml"] == "ഗുഡ് മോർണിംഗ്, നമസ്കാരം"
    assert afternoon["time_period"] == "afternoon"
    assert afternoon["time_greeting_en"] == "Good afternoon"
    assert evening["time_period"] == "evening"
    assert evening["time_greeting_ml"] == "ഗുഡ് ഈവനിംഗ്, നമസ്കാരം"

    payload = build_conversation_initiation_payload(datetime(2026, 12, 10, 15, 30, tzinfo=IST))
    assert payload["type"] == "conversation_initiation_client_data"
    assert payload["dynamic_variables"]["ist_time"] == "03:30 PM IST"

    endpoint_res = client.get("/agent/initiation-payload")
    assert endpoint_res.status_code == 200
    assert endpoint_res.json()["elevenlabs_config"]["tts"]["model_id"] == "eleven_v4_turbo"
    assert V1_ELEVENLABS_CONFIG["tts"]["stability"] == 0.90
    assert V1_ELEVENLABS_CONFIG["turn"]["turn_eagerness"] == "patient"


def test_receptionist_prompt_safety_and_kochi_rules(client):
    prompt = build_receptionist_system_prompt(
        clinic_name="Sreerudra Ayurveda — Alappuzha (HQ)",
        knowledge_base="Oncology & Panchakarma",
        clinic_id="br-alappuzha",
    )
    assert "താങ്കൾ / താങ്കളുടെ" in prompt
    assert "മുക്ക് വേദന" in prompt and "മുട്ടുവേദന" in prompt
    assert "108 or 112" in prompt
    assert "GUARDIAN RULE" in prompt
    assert "NO MEDICAL ADVICE OR DIAGNOSIS" in prompt

    kochi_prompt = build_receptionist_system_prompt(
        clinic_name="Sreerudra Ayurveda — Kochi",
        knowledge_base="Opening soon",
        clinic_id="br-kochi",
        branch_status="opening_soon",
        opens_on="2026-12-20",
    )
    assert "Do NOT book OP slots for this branch yet" in kochi_prompt

    mgmt = _login(client, "mgmt@sreerudra.in")
    cfg = client.get("/api/v1/branches/br-alappuzha/agent-config", headers={"Authorization": f"Bearer {mgmt}"})
    assert cfg.status_code == 200
    assert "Dr. K. S. Vishnu Nampoothiry" in cfg.json()["compiled_system_prompt"] or "Oncology" in cfg.json()["compiled_system_prompt"]


def test_doctor_weekday_ist_slot_math_and_strict_match(client):
    ah = {"X-Agent-Secret": "dev-agent-secret-alappuzha", "X-Call-Session-Id": "cs-demo-1"}
    next_tue = _next_weekday(1)
    next_wed = _next_weekday(2)
    next_fri = _next_weekday(4)

    # Dr. Reshma Paul works Mon, Wed, Fri, Sat (NOT Tuesday)
    tuesday = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": "Dr. Reshma", "date_time": next_tue})
    assert tuesday.status_code == 200
    assert tuesday.json()["available"] is False
    assert tuesday.json()["slots"] == []
    assert tuesday.json()["consultation_fee"] == 450.0

    # Next Wednesday has 30-min slots 10:00..15:30
    wednesday = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": "Dr. Reshma Paul", "date_time": next_wed})
    assert wednesday.status_code == 200
    assert wednesday.json()["available"] is True
    assert wednesday.json()["slots"][0] == "10:00"
    assert wednesday.json()["slots"][1] == "10:30"

    # Dr. Vishnu (Rs 750) has slots starting 09:00 on Friday
    vishnu = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": "Vishnu Nampoothiry", "date_time": next_fri})
    assert vishnu.status_code == 200
    assert vishnu.json()["consultation_fee"] == 750.0
    assert "09:00" in vishnu.json()["slots"]

    # Unknown doctor name MUST NOT fall back silently
    missing = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": "Dr. NonExistent", "date_time": next_fri})
    assert missing.status_code == 404
    assert missing.json()["code"] == "DOCTOR_NOT_FOUND"
    assert len(missing.json()["details"]["available_doctors"]) >= 6


def test_past_ist_slots_excluded(isolated_db):
    conn = get_connection(str(isolated_db))
    try:
        res = compute_slots_for_date(
            conn,
            tenant_id="ten-sreerudra",
            doctor_id="doc-amritha",
            branch_id="br-alappuzha",
            date_str="2026-12-09",
            now_ist=datetime(2026, 12, 9, 11, 15, tzinfo=IST),
        )
        status_by_time = {s["time_label"]: s["status"] for s in res["slots"]}
        assert status_by_time["10:00"] == "past"
        assert status_by_time["11:00"] == "past"
        assert status_by_time["11:30"] == "free"
        assert "11:00" not in res["free_slots"]
        assert "11:30" in res["free_slots"]
    finally:
        conn.close()


def test_v1_ayur_code_emergency_ticket_and_post_call_aliases(client):
    ah = {"X-Agent-Secret": "dev-agent-secret-alappuzha", "X-Call-Session-Id": "cs-demo-1"}

    # Book directly with AYUR-xxxx confirmation code & lookup by code
    future_mon = _next_weekday(0)
    booked = client.post(
        "/agent/tools/book_appointment",
        headers=ah,
        json={
            "doctor_name": "Dr. Amritha R. S.",
            "patient_name": "Sreedharan",
            "patient_age": "62",
            "patient_phone": "+91 98471 22310",
            "appointment_time": f"{future_mon}T10:30:00+05:30",
            "notes": "Sciatica pain at Alappuzha",
        },
    )
    assert booked.status_code == 200, booked.text
    code = booked.json()["confirmation_id"]
    assert code.startswith("AYUR-")

    found = client.post("/agent/tools/find_appointment", headers=ah, json={"confirmation_code": code})
    assert found.status_code == 200
    assert found.json()["found"] is True
    assert found.json()["appointments"][0]["confirmation_code"] == code

    # Emergency keyword auto-detects urgency & adds 108/112 instruction + ESC ticket
    esc = client.post(
        "/agent/tools/escalate_to_staff",
        headers=ah,
        json={"patient_name": "Sreedharan", "reason": "Caller reports severe chest pain"},
    )
    assert esc.status_code == 200
    assert esc.json()["ticket_id"].startswith("ESC-")
    assert esc.json()["urgency"] == "emergency"
    assert "108 or 112" in esc.json()["emergency_instruction"]

    # v1 post-call webhook payload aliases
    v1_payload = {
        "call_id": "v1-call-9001",
        "from_number": "9847122310",
        "duration_secs": 95,
        "audio_url": "https://cdn.example.com/v1-call-9001.mp3",
        "transcript": [
            {"role": "agent", "message": "ഗുഡ് ആഫ്റ്റർനൂൺ, നമസ്കാരം."},
            {"role": "user", "message": "ഡോക്ടർ അമൃതയെ കാണണം."},
        ],
        "analysis": {
            "transcript_summary": "Caller booked sciatica consultation with Dr. Amritha.",
            "sentiment": "positive",
        },
    }
    pc = client.post("/hooks/elevenlabs/post-call", json=v1_payload)
    assert pc.status_code == 200
    assert pc.json()["idempotent_replay"] is False
    assert pc.json()["transcript_lines"] == 2
    assert pc.json()["sentiment"] == "positive"

    replay = client.post("/hooks/elevenlabs/post-call", json=v1_payload)
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
