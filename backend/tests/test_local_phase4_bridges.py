import asyncio
import json

import httpx

from app.core.config import settings
from app.core.database import get_connection
from app.integrations.email.sender import send_email
from app.integrations.payments.gateways import PaymentGatewayClient
from app.integrations.storage.s3_recordings import RecordingStorageService
from app.integrations.whatsapp.client import WhatsAppCloudClient, dispatch_whatsapp_message
from app.workers.scheduler import reconcile_pending_payments


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_local_phase4_email_s3_and_recording_download(tmp_path, monkeypatch):
    # 1. Email simulated local mode + SMTP branch
    res_sim = send_email(to_email="mgmt@sreerudra.in", subject="Test", body_text="Hello", smtp_host="")
    assert res_sim["sent"] is True and res_sim["mode"] == "simulated"

    # 2. Recording download + S3 upload/presign mock
    monkeypatch.setattr(settings, "s3_bucket", "sreerudra-test-bucket")
    uploaded = {}

    class FakeS3:
        def put_object(self, **kwargs):
            uploaded.update(kwargs)

        def generate_presigned_url(self, op, Params, ExpiresIn):
            return f"https://{Params['Bucket']}.s3.amazonaws.com/{Params['Key']}?X-Amz-Expires={ExpiresIn}"

    transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b"FAKE_MP3_BYTES"))
    svc = RecordingStorageService(local_dir=str(tmp_path), s3_client=FakeS3())
    key = asyncio.run(
        svc.download_and_store_url(
            tenant_id="ten-sreerudra",
            call_id="call-rec-1",
            recording_url="https://recordings.example.com/call-rec-1.mp3",
            transport=transport,
        )
    )
    assert key == "ten-sreerudra/calls/call-rec-1.mp3"
    assert uploaded["Bucket"] == "sreerudra-test-bucket"
    assert uploaded["Body"] == b"FAKE_MP3_BYTES"
    signed = svc.get_signed_playback_url(key)
    assert signed and "X-Amz-Expires=900" in signed


def test_local_phase4_whatsapp_embedded_signup_dispatch_and_account_updates(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    # 1. Embedded Signup stores encrypted token
    signup = client.post(
        "/api/v1/integrations/whatsapp/embedded-signup",
        headers=mh,
        json={"code": "meta_auth_code_9988", "waba_id": "waba-123", "phone_number_id": "pn-555"},
    )
    assert signup.status_code == 200, signup.text
    assert signup.json()["connected"] is True

    # 2. Live Graph API outbound dispatch helper via MockTransport
    sent_payloads = []

    def handler(req: httpx.Request) -> httpx.Response:
        sent_payloads.append(json.loads(req.content.decode("utf-8")))
        return httpx.Response(200, json={"messages": [{"id": "wamid.test123"}]})

    wa_client = WhatsAppCloudClient(transport=httpx.MockTransport(handler))
    conn = get_connection()
    try:
        dispatch_res = asyncio.run(
            dispatch_whatsapp_message(
                conn,
                tenant_id="ten-sreerudra",
                to_phone_e164="+919847122310",
                body_text="Appointment confirmed",
                client=wa_client,
            )
        )
        assert dispatch_res["dispatched"] is True
        assert sent_payloads[0]["to"] == "919847122310"
    finally:
        conn.close()

    # 3. Meta account_updates webhook updates integration status & audit log
    acc = client.post(
        "/hooks/whatsapp",
        json={
            "tenant_id": "ten-sreerudra",
            "entry": [{"changes": [{"field": "account_updates", "value": {"event": "ACCOUNT_REVIEW_APPROVED"}}]}],
        },
    )
    assert acc.status_code == 200, acc.text
    assert acc.json()["account_update"] == "ACCOUNT_REVIEW_APPROVED"
    assert acc.json()["integration_status"] == "connected"


def test_local_phase4_exotel_voicebot_websocket_and_payment_reconcile(client):
    # 1. Bidirectional Exotel WS bridge
    with client.websocket_connect("/ws/exotel/voicebot?branch_id=br-alappuzha&call_session_id=sess-ws-1") as ws:
        ready = ws.receive_json()
        assert ready["event"] == "ready"
        assert ready["call_session_id"] == "sess-ws-1"

        ws.send_json({"event": "start", "start": {"stream_sid": "str-1", "from": "+919847001122"}})
        started = ws.receive_json()
        assert started["event"] == "session_started" and started["stream_sid"] == "str-1"

        ws.send_json({"event": "media", "media": {"chunk": 1, "payload": "AAAA"}})
        ack = ws.receive_json()
        assert ack["event"] == "media_ack" and ack["frames_received"] == 1

        ws.send_json({"event": "dtmf", "dtmf": {"digit": "0"}})
        dtmf = ws.receive_json()
        assert dtmf["event"] == "dtmf_ack" and dtmf["transfer_requested"] is True

        ws.send_json({"event": "stop"})
        stopped = ws.receive_json()
        assert stopped["event"] == "session_stopped" and stopped["frames_received"] == 1

    # 2. Razorpay missed-webhook payment reconcile
    conn = get_connection()
    conn.execute(
        "INSERT INTO payments (id, tenant_id, branch_id, lead_id, patient_name, amount, currency, gateway, provider_order_id, status, expires_at) VALUES ('pay-rec-1', 'ten-sreerudra', 'br-alappuzha', 'lead-1002', 'Ramesh Nair', 750, 'INR', 'razorpay', 'order_rzp_missed_1', 'awaiting_payment', 'Pending')"
    )
    conn.commit()
    try:
        old_id, old_sec = settings.razorpay_key_id, settings.razorpay_key_secret
        settings.razorpay_key_id = "rzp_test_1"
        settings.razorpay_key_secret = "rzp_sec_1"
        try:
            transport = httpx.MockTransport(
                lambda req: httpx.Response(200, json={"items": [{"id": "pay_live_999", "status": "captured"}]})
            )
            gw = PaymentGatewayClient(transport=transport)
            rec = asyncio.run(reconcile_pending_payments(conn, tenant_id="ten-sreerudra", gateway_client=gw))
            conn.commit()
            assert rec["recovered_count"] >= 1 and "pay-rec-1" in rec["recovered_ids"]
            row = conn.execute("SELECT status, provider_payment_id FROM payments WHERE id = 'pay-rec-1'").fetchone()
            assert row["status"] == "upcoming" and row["provider_payment_id"] == "pay_live_999"
        finally:
            settings.razorpay_key_id = old_id
            settings.razorpay_key_secret = old_sec
    finally:
        conn.close()
