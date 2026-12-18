import hashlib
import hmac
import json


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_agent_tools_auth_and_booking_sequence(client):
    no_auth = client.post("/agent/tools/lookup_caller", json={})
    assert no_auth.status_code == 401

    bad_auth = client.post(
        "/agent/tools/lookup_caller",
        headers={"X-Agent-Secret": "wrong-secret"},
        json={},
    )
    assert bad_auth.status_code == 401

    ah = {"X-Agent-Secret": "dev-agent-secret-alappuzha", "X-Call-Session-Id": "cs-demo-1"}
    lookup = client.post("/agent/tools/lookup_caller", headers=ah, json={})
    assert lookup.status_code == 200
    assert lookup.json()["found"] is True

    slots = client.post("/agent/tools/get_available_slots", headers=ah, json={"doctor_id": "doc-amritha", "date": "2026-12-18"})
    assert slots.status_code == 200
    assert "10:00" in slots.json()["slots"]

    hold = client.post(
        "/agent/tools/hold_slot",
        headers=ah,
        json={"doctor_id": "doc-amritha", "lead_id": "lead-1001", "patient_name": "Lakshmi Amma", "date": "2026-12-18", "time_label": "10:00"},
    )
    assert hold.status_code == 200
    apt_id = hold.json()["appointment_id"]

    confirm = client.post("/agent/tools/confirm_booking", headers=ah, json={"appointment_id": apt_id})
    assert confirm.status_code == 200
    assert confirm.json()["status"] == "confirmed"

    payload = {
        "provider_conversation_id": "conv-postcall-001",
        "caller_name": "Lakshmi Amma",
        "caller_phone": "+919847122310",
        "outcome": "Booked OP consultation",
        "summary": "Booked 10:00 slot with Dr. Anjali Varma",
        "transcript": [{"speaker": "AI", "text": "നമസ്കാരം"}],
    }
    first_pc = client.post("/hooks/elevenlabs/post-call", json=payload)
    assert first_pc.status_code == 200
    assert first_pc.json()["idempotent_replay"] is False

    replay_pc = client.post("/hooks/elevenlabs/post-call", json=payload)
    assert replay_pc.status_code == 200
    assert replay_pc.json()["idempotent_replay"] is True


def test_unmapped_meta_lead_routes_to_hq(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    before = client.get("/api/v1/lead-sources", headers=mh).json()["unmapped_count"]
    res = client.post(
        "/hooks/meta/leadgen",
        json={"form_id": "form_unmapped_999", "form_name": "Winter Spine Campaign", "full_name": "Suresh Menon", "phone": "+91 98470 88990"},
    )
    assert res.status_code == 200
    assert res.json()["routed_to_head_office"] is True
    assert res.json()["branch_id"] == "br-alappuzha"

    after = client.get("/api/v1/lead-sources", headers=mh).json()["unmapped_count"]
    assert after == before + 1


def test_web_form_hmac_verification(client):
    body_bytes = json.dumps({"name": "Anitha", "phone": "+91 98470 44332", "concern": "Arthritis"}).encode("utf-8")
    bad = client.post(
        "/hooks/web-form",
        headers={"X-Web-Api-Key": "dev-web-form-secret", "X-Web-Form-Signature": "bad-sig", "Content-Type": "application/json"},
        content=body_bytes,
    )
    assert bad.status_code == 401

    good_sig = hmac.new(b"dev-web-form-secret", body_bytes, hashlib.sha256).hexdigest()
    good = client.post(
        "/hooks/web-form",
        headers={"X-Web-Api-Key": "dev-web-form-secret", "X-Web-Form-Signature": good_sig, "Content-Type": "application/json"},
        content=body_bytes,
    )
    assert good.status_code == 200
    assert good.json()["ok"] is True


def test_voice_consent_required_and_revoke(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    no_consent = client.post(
        "/api/v1/voices",
        headers=mh,
        json={"name": "Unauthorized Voice", "owner_name": "Someone", "consent_proof": "", "consent_signed": False},
    )
    assert no_consent.status_code == 422

    revoke = client.post("/api/v1/voices/vc-clone-devika/revoke", headers=mh)
    assert revoke.status_code == 200
    assert revoke.json()["status"] == "revoked"
    assert revoke.json()["fallback_voice_id"] == "vc-lib-default"
    assert "br-alappuzha" in revoke.json()["fallback_branches"]


def test_onboarding_golive_gate_and_templates_and_feedback(client):
    plat = _login(client, "support@marketbytes.in")
    mgmt = _login(client, "mgmt@sreerudra.in")
    ph = {"Authorization": f"Bearer {plat}"}
    mh = {"Authorization": f"Bearer {mgmt}"}

    blocked = client.post("/api/v1/platform/onboarding/go-live", headers=ph)
    assert blocked.status_code == 400
    assert 3 in blocked.json()["details"]["incomplete_steps"]

    for step in range(3, 9):
        s_res = client.post("/api/v1/platform/onboarding/step", headers=ph, json={"step": step, "completed": True})
        assert s_res.status_code == 200

    ready = client.post("/api/v1/platform/onboarding/go-live", headers=ph)
    assert ready.status_code == 200
    assert ready.json()["went_live"] is True

    # Unapproved WhatsApp template blocked in cadence rules
    bad_cad = client.patch("/api/v1/cadences/cad-1", headers=mh, json={"template_name": "seasonal_karkidaka_offer"})
    assert bad_cad.status_code == 422
    assert bad_cad.json()["code"] == "UNAPPROVED_TEMPLATE"

    # Low rating (1-2) pauses promos + creates complaint task
    fb = client.post("/api/v1/feedback", headers=mh, json={"branch_id": "br-alappuzha", "lead_id": "lead-1001", "patient_name": "Lakshmi Amma", "rating": 2, "comment": "Wait time too long"})
    assert fb.status_code == 201
    assert fb.json()["feedback"]["promos_paused"] is True
