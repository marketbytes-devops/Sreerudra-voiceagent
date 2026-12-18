from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from pathlib import Path

import httpx
import pytest

from app.core.config import settings
from app.integrations.elevenlabs.live_provider import ElevenLabsVoiceProvider
from app.integrations.exotel.client import ExotelClient
from app.integrations.meta.leadgen import MetaLeadAdsClient
from app.integrations.storage.s3_recordings import RecordingStorageService
from app.integrations.whatsapp.client import WhatsAppCloudClient, verify_meta_hub_signature


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


@pytest.mark.anyio
async def test_elevenlabs_exotel_whatsapp_meta_mock_transports():
    captured_requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(f"{request.method} {request.url.path}")
        if request.url.path.endswith("/voices/add"):
            return httpx.Response(200, json={"voice_id": "el_voice_999"})
        if request.url.path.endswith("/oauth/access_token"):
            return httpx.Response(200, json={"access_token": "waba_tok_123"})
        if request.url.path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "wamid.123"}]})
        if request.url.path.endswith("/Calls/connect.json"):
            return httpx.Response(200, json={"Call": {"Sid": "exo_call_1"}})
        if request.url.path.endswith("/lg_lead_1"):
            return httpx.Response(200, json={"id": "lg_lead_1", "field_data": []})
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    el = ElevenLabsVoiceProvider(api_key="test-el-key", transport=transport)
    created = await el.create_voice("Asha Clone", b"audio", "asha.mp3")
    assert created["provider_voice_id"] == "el_voice_999"
    await el.set_agent_voice("ag_1", "el_voice_999")
    await el.sync_knowledge("ag_1", [{"title": "OP Hours"}])
    await el.delete_voice("el_voice_999")

    exo = ExotelClient(sid="sr1", api_key="k", api_token="t", transport=transport)
    call_res = await exo.initiate_click_to_call(from_number="+919847010003", to_number="+919847122310", caller_id="04772266778", status_callback_url="https://api.example/hooks/exotel/status")
    assert call_res["Call"]["Sid"] == "exo_call_1"
    assert "call_session_id=cs-1" in exo.build_voicebot_ws_url("wss://voice.example/ws", branch_id="br-alappuzha", call_session_id="cs-1")

    wa = WhatsAppCloudClient(transport=transport)
    tok = await wa.exchange_embedded_signup_code(code="c1", app_id="a1", app_secret="s1")
    assert tok["access_token"] == "waba_tok_123"
    sent = await wa.send_template_message(phone_number_id="pn1", access_token="t1", to_phone_e164="+919847122310", template_name="sreerudra_welcome_ml", body_params=["Lakshmi"])
    assert sent["messages"][0]["id"] == "wamid.123"

    meta = MetaLeadAdsClient(transport=transport)
    lg = await meta.fetch_lead_details("lg_lead_1", "page_tok")
    assert lg["id"] == "lg_lead_1"
    assert len(captured_requests) == 8


def test_meta_hub_signature_and_recording_90day_retention(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_secret", "test-meta-secret")
    raw = json.dumps({"from_phone": "+919847122310", "sender_name": "Test", "text": "STOP"}).encode("utf-8")

    bad = client.post("/hooks/whatsapp", headers={"X-Hub-Signature-256": "sha256=bad", "Content-Type": "application/json"}, content=raw)
    assert bad.status_code == 401

    good_sig = "sha256=" + hmac.new(b"test-meta-secret", raw, hashlib.sha256).hexdigest()
    assert verify_meta_hub_signature(raw, good_sig, "test-meta-secret") is True
    good = client.post("/hooks/whatsapp", headers={"X-Hub-Signature-256": good_sig, "Content-Type": "application/json"}, content=raw)
    assert good.status_code == 200 and good.json()["opted_out"] is True

    # Recording retention: <=90d returns signed playback URL, >90d returns None
    store = RecordingStorageService(local_dir=str(tmp_path / "rec"))
    key = store.save_local_recording("ten-sreerudra", "call-1", b"mp3-bytes")
    assert store.get_signed_playback_url(key, started_at=datetime.now(timezone.utc) - timedelta(days=5)) is not None
    assert store.get_signed_playback_url(key, started_at=datetime.now(timezone.utc) - timedelta(days=95)) is None


def test_integration_test_endpoint_hms_csv_and_secret_scan(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    # Save & test integration + inspect deploy version + sync HMS CSV
    save = client.put("/api/v1/integrations/email", headers=mh, json={"secrets": {"smtp_pass": "hidden-pw"}, "webhook_url": ""})
    assert save.status_code == 200
    assert "hidden-pw" not in save.text

    test_conn = client.post("/api/v1/integrations/email/test", headers=mh)
    assert test_conn.status_code == 200
    assert test_conn.json()["status"] == "OK"
    assert len(test_conn.json()["dns_records"]) == 3

    ver = client.get("/api/v1/version")
    assert ver.status_code == 200 and ver.json()["recording_retention_days"] == 90

    # Hold booking then confirm via HMS CSV exchange
    ah = {"X-Agent-Secret": "dev-agent-secret-alappuzha"}
    booked = client.post(
        "/agent/tools/book_appointment",
        headers=ah,
        json={"doctor_name": "Dr. Rabith K. Rajan", "patient_name": "HMS Patient", "appointment_time": "2027-01-20T10:00:00+05:30"},
    ).json()
    csv_payload = f"confirmation_code,status\n{booked['confirmation_id']},visited\n"
    sync = client.post("/api/v1/integrations/hms/sync-csv", headers=mh, json={"csv_text": csv_payload})
    assert sync.status_code == 200 and sync.json()["appointments_checked_in"] == 1

    # Secret hygiene check across repo source
    repo_root = Path(__file__).resolve().parents[2]
    for folder in (repo_root / "backend" / "app", repo_root / "frontend" / "app"):
        for fpath in folder.rglob("*.py"):
            txt = fpath.read_text(encoding="utf-8", errors="ignore")
            assert "sk_live_" not in txt, f"Live key leaked in {fpath}"
            assert "sk_test_" not in txt, f"Test key leaked in {fpath}"
