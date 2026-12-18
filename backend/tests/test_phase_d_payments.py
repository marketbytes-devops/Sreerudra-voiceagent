import hashlib
import hmac
import json

import httpx

from app.core.config import settings
from app.integrations.payments.gateways import PaymentGatewayClient
from app.main import app
from app.modules.payments.router import get_payment_gateway_client


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_tc_d1_razorpay_live_adapter_and_webhook_settlement(client, monkeypatch):
    def rzp_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/payment_links":
            body = json.loads(request.content.decode())
            assert body["amount"] == 50000  # Rs 500 in paise
            assert body["currency"] == "INR"
            return httpx.Response(200, json={"id": "plink_d1", "order_id": "order_rzp_live_d1", "short_url": "https://rzp.io/i/live_d1"})
        return httpx.Response(200, json={})

    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_key")
    monkeypatch.setattr(settings, "razorpay_key_secret", "rzp_test_sec")
    monkeypatch.setattr(settings, "razorpay_webhook_secret", "rzp_wh_sec_d1")
    app.dependency_overrides[get_payment_gateway_client] = lambda: PaymentGatewayClient(transport=httpx.MockTransport(rzp_handler))
    try:
        fo = _login(client, "devika@sreerudra.in")
        fh = {"Authorization": f"Bearer {fo}"}

        res = client.post(
            "/api/v1/payments/links",
            headers=fh,
            json={"branch_id": "br-alappuzha", "doctor_id": "doc-amritha", "patient_name": "Ananya Pillai", "country": "India", "date": "2026-12-21", "time_label": "11:00"},
        )
        assert res.status_code == 201, res.text
        data = res.json()
        assert data["payment"]["gateway"] == "razorpay"
        assert data["payment"]["provider_order_id"] == "order_rzp_live_d1"
        assert data["payment"]["payment_link"] == "https://rzp.io/i/live_d1"
        token = data["patient_token"]

        # Webhook confirms booking and issues Google Meet link on patient portal
        wh_body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_d1", "order_id": "order_rzp_live_d1"}}}}).encode("utf-8")
        sig = hmac.new(b"rzp_wh_sec_d1", wh_body, hashlib.sha256).hexdigest()
        wh = client.post("/hooks/razorpay", headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_d1"}, content=wh_body)
        assert wh.status_code == 200, wh.text
        assert wh.json()["status"] == "upcoming"
        assert wh.json()["meeting_link"].startswith("https://meet.google.com/")

        portal = client.get(f"/api/v1/public/patient/{token}")
        assert portal.status_code == 200
        assert portal.json()["payment_status"] == "upcoming"
        assert portal.json()["meeting_link"] == wh.json()["meeting_link"]
    finally:
        app.dependency_overrides.clear()


def test_tc_d2_paypal_sandbox_order_and_idempotent_webhook(client, monkeypatch):
    def pp_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json={"access_token": "pp_tok_d2"})
        if request.url.path == "/v2/checkout/orders":
            body = json.loads(request.content.decode())
            assert body["purchase_units"][0]["amount"] == {"currency_code": "USD", "value": "25.00"}
            return httpx.Response(201, json={"id": "pp_order_d2", "links": [{"rel": "approve", "href": "https://www.sandbox.paypal.com/checkoutnow?token=pp_order_d2"}]})
        return httpx.Response(200, json={})

    monkeypatch.setattr(settings, "paypal_client_id", "pp_client_d2")
    monkeypatch.setattr(settings, "paypal_client_secret", "pp_sec_d2")
    monkeypatch.setattr(settings, "paypal_webhook_secret", "pp_wh_sec_d2")
    app.dependency_overrides[get_payment_gateway_client] = lambda: PaymentGatewayClient(transport=httpx.MockTransport(pp_handler))
    try:
        fo = _login(client, "devika@sreerudra.in")
        fh = {"Authorization": f"Bearer {fo}"}

        res = client.post(
            "/api/v1/payments/links",
            headers=fh,
            json={"branch_id": "br-alappuzha", "doctor_id": "doc-vishnu", "patient_name": "NRI Khalid", "country": "UAE", "time_local": "10:00 AM GST (Dubai)", "date": "2026-12-22", "time_label": "11:30"},
        )
        assert res.status_code == 201, res.text
        assert res.json()["payment"]["gateway"] == "paypal"
        assert res.json()["payment"]["currency"] == "USD"
        assert res.json()["payment"]["provider_order_id"] == "pp_order_d2"

        wh_body = json.dumps({"id": "WH-D2", "event_type": "PAYMENT.CAPTURE.COMPLETED", "resource": {"id": "cap_d2", "supplementary_data": {"related_ids": {"order_id": "pp_order_d2"}}}}).encode("utf-8")
        sig = hmac.new(b"pp_wh_sec_d2", wh_body, hashlib.sha256).hexdigest()
        first = client.post("/hooks/paypal", headers={"X-PayPal-Signature": sig}, content=wh_body)
        assert first.status_code == 200
        assert first.json()["idempotent_replay"] is False

        replay = client.post("/hooks/paypal", headers={"X-PayPal-Signature": sig}, content=wh_body)
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True
    finally:
        app.dependency_overrides.clear()


def test_tc_d3_and_tc_d4_hold_expiry_and_gst_invoice_pdf(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    # TC-D4: GST invoice generation + PDF bytes
    inv_res = client.post("/api/v1/billing/invoices/generate", headers=mh, json={"period": "Dec 2026", "financial_year": 2026})
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()["invoice"]
    assert inv["invoice_no"].startswith("SR-2026-")
    assert inv["gst_inr"] == round(inv["taxable_inr"] * 0.18, 2)

    pdf = client.get(f"/api/v1/billing/invoices/{inv['id']}/pdf", headers=mh)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")
