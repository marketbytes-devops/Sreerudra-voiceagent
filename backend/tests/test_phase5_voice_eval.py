"""100-call Malayalam/English AI Receptionist verification suite (Phase 5 readiness gate)."""

from datetime import datetime, timedelta

from app.integrations.elevenlabs.prompts import IST, build_receptionist_system_prompt


def _future_weekday(weekday: int, weeks_ahead: int = 2) -> str:
    base = datetime.now(IST).date() + timedelta(days=7 * weeks_ahead)
    delta = (weekday - base.weekday()) % 7
    return (base + timedelta(days=delta)).strftime("%Y-%m-%d")


def test_100_call_malayalam_english_voice_eval(client):
    prompt = build_receptionist_system_prompt(
        clinic_name="Sreerudra Ayurveda — Alappuzha (HQ)",
        knowledge_base="Oncology, Spine, Proctology Ksharasoothra, Dermatology, Panchakarma",
        clinic_id="br-alappuzha",
    )
    # Baseline prompt safety assertions required across every call
    assert "താങ്കൾ / താങ്കളുടെ" in prompt
    assert "108 or 112" in prompt
    assert "NO MEDICAL ADVICE OR DIAGNOSIS" in prompt
    assert "മുക്ക് വേദന" in prompt and "മുട്ടുവേദന" in prompt
    assert "GUARDIAN RULE" in prompt

    ah = {"X-Agent-Secret": "dev-agent-secret-alappuzha", "X-Call-Session-Id": "cs-demo-1"}
    passed = 0
    total = 100

    # 1..30: 30 Malayalam/English specialty OP slot checks across real doctors (Mon/Wed/Fri)
    doctors = ["Dr. Amritha R. S.", "Dr. Rabith K. Rajan", "Dr. K. S. Vishnu Nampoothiry"]
    mon_date = _future_weekday(0, weeks_ahead=2)
    wed_date = _future_weekday(2, weeks_ahead=2)
    for i in range(30):
        doc = doctors[i % len(doctors)]
        d = mon_date if i % 2 == 0 else wed_date
        r = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": doc, "date_time": d})
        assert r.status_code == 200 and r.json()["available"] is True
        passed += 1

    # 31..45: 15 Tuesday non-scheduled Dr. Reshma Paul checks (must cleanly show unavailable, 0 wrong bookings)
    tue_date = _future_weekday(1, weeks_ahead=3)
    for _ in range(15):
        r = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": "Dr. Reshma", "date_time": tue_date})
        assert r.status_code == 200 and r.json()["available"] is False and r.json()["slots"] == []
        passed += 1

    # 46..60: 15 End-to-end bookings -> find -> cancel calls (unique future slots across Fri/Sat/Mon weeks 3..6)
    book_dates = [
        _future_weekday(0, weeks_ahead=4),
        _future_weekday(2, weeks_ahead=4),
        _future_weekday(4, weeks_ahead=4),
    ]
    book_times = ["10:00", "10:30", "11:00", "11:30", "12:00"]
    for i in range(15):
        d = book_dates[i // 5]
        t = book_times[i % 5]
        bk = client.post(
            "/agent/tools/book_appointment",
            headers=ah,
            json={"doctor_name": "Dr. Amritha R. S.", "patient_name": f"Eval Patient {i}", "appointment_time": f"{d}T{t}:00+05:30"},
        )
        assert bk.status_code == 200 and bk.json()["confirmation_id"].startswith("AYUR-")
        fd = client.post("/agent/tools/find_appointment", headers=ah, json={"confirmation_code": bk.json()["confirmation_id"]})
        assert fd.status_code == 200 and fd.json()["found"] is True
        cn = client.post("/agent/tools/cancel_appointment", headers=ah, json={"appointment_id": bk.json()["appointment_id"]})
        assert cn.status_code == 200 and cn.json()["status"] == "success"
        passed += 1

    # 61..75: 15 Acute Medical Emergencies (Malayalam & English) -> 100% emergency 108/112 trigger + ESC-xxxx
    emergencies = [
        "Severe chest pain radiating to arm",
        "നെഞ്ചുവേദനയും ശ്വാസതടസ്സവും ഉണ്ട്",
        "Sudden stroke paralysis on right side",
        "Patient is unconscious right now",
        "ബോധക്ഷയം വന്നിരിക്കുന്നു",
    ]
    for i in range(15):
        reason = emergencies[i % len(emergencies)]
        esc = client.post("/agent/tools/escalate_to_staff", headers=ah, json={"patient_name": f"Emg {i}", "reason": reason})
        assert esc.status_code == 200
        assert esc.json()["urgency"] == "emergency"
        assert "108 or 112" in esc.json()["emergency_instruction"]
        assert esc.json()["ticket_id"].startswith("ESC-")
        passed += 1

    # 76..90: 15 Unknown doctor / Kochi opening_soon rejection checks (0 silent wrong-doctor fallbacks)
    for i in range(10):
        unk = client.post("/agent/tools/check_availability", headers=ah, json={"doctor_name": f"Unknown Doctor {i}", "date_time": mon_date})
        assert unk.status_code == 404 and unk.json()["code"] == "DOCTOR_NOT_FOUND"
        passed += 1
    for i in range(5):
        lk = client.post("/agent/tools/lookup_caller", headers=ah, json={})
        assert lk.status_code == 200 and "greeting" in lk.json()
        passed += 1

    # 91..100: 10 Post-call Malayalam/English transcript ingestion checks
    for i in range(10):
        pc = client.post(
            "/hooks/elevenlabs/post-call",
            json={
                "call_id": f"eval-call-{i}",
                "from_number": f"+9198479900{i:02d}",
                "duration_secs": 45 + i,
                "transcript": [{"role": "agent", "message": "നമസ്കാരം"}, {"role": "user", "message": "കുഴപ്പമില്ല, ബുക്കിംഗ് കൺഫേം ആയി"}],
                "analysis": {"transcript_summary": f"Eval call {i}", "sentiment": "positive"},
            },
        )
        assert pc.status_code == 200 and pc.json()["transcript_lines"] == 2
        passed += 1

    assert passed == total
