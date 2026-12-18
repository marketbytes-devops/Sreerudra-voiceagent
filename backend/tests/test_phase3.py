from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json

from app.core.config import settings
from app.core.database import get_connection


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def _sign(body_bytes: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()


def test_create_payment_link_uses_doctor_fee_and_razorpay_or_paypal(client):
    fo = _login(client, "devika@sreerudra.in")
    fh = {"Authorization": f"Bearer {fo}"}

    # Indian patient -> Razorpay INR, strictly doctor's fee (Rs 500 for Dr. Amritha)
    inr = client.post(
        "/api/v1/payments/links",
        headers=fh,
        json={"branch_id": "br-alappuzha", "doctor_id": "doc-amritha", "lead_id": "lead-1001", "patient_name": "Lakshmi", "country": "India", "date": "2026-12-18", "time_label": "10:00"},
    )
    assert inr.status_code == 201, inr.text
    assert inr.json()["payment"]["gateway"] == "razorpay"
    assert inr.json()["payment"]["currency"] == "INR"
    assert inr.json()["payment"]["amount"] == 500.0
    assert inr.json()["confirmation_id"].startswith("AYUR-")

    # NRI patient -> PayPal USD, strictly doctor's USD fee ($25 for Dr. Vishnu)
    usd = client.post(
        "/api/v1/payments/links",
        headers=fh,
        json={"branch_id": "br-alappuzha", "doctor_id": "doc-vishnu", "lead_id": "lead-1001", "patient_name": "Mathew", "country": "UAE", "date": "2026-12-18", "time_label": "11:00"},
    )
    assert usd.status_code == 201, usd.text
    assert usd.json()["payment"]["gateway"] == "paypal"
    assert usd.json()["payment"]["currency"] == "USD"
    assert usd.json()["payment"]["amount"] == 25.0


def test_razorpay_raw_hmac_and_idempotency(client):
    fo = _login(client, "devika@sreerudra.in")
    fh = {"Authorization": f"Bearer {fo}"}

    created = client.post(
        "/api/v1/payments/links",
        headers=fh,
        json={"branch_id": "br-alappuzha", "doctor_id": "doc-amritha", "lead_id": "lead-1001", "patient_name": "Ramesh", "country": "India", "date": "2026-12-19", "time_label": "10:30"},
    ).json()
    order_id = created["payment"]["provider_order_id"]
    token = created["patient_token"]

    raw = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_test_1", "order_id": order_id}}}}).encode("utf-8")

    # Bad signature -> 401
    bad = client.post(
        "/hooks/razorpay",
        headers={"X-Razorpay-Signature": "bad", "X-Razorpay-Event-Id": "evt_1", "Content-Type": "application/json"},
        content=raw,
    )
    assert bad.status_code == 401

    # Valid signature -> confirms slot + generates Meet link
    sig = _sign(raw, settings.razorpay_webhook_secret)
    good = client.post(
        "/hooks/razorpay",
        headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_1", "Content-Type": "application/json"},
        content=raw,
    )
    assert good.status_code == 200
    assert good.json()["status"] == "upcoming"
    assert "meet.google.com" in good.json()["meeting_link"]

    # Replay same event id -> idempotent no-op
    replay = client.post(
        "/hooks/razorpay",
        headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_1", "Content-Type": "application/json"},
        content=raw,
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True

    # Patient link reflects paid Meet link without auth
    portal = client.get(f"/api/v1/public/patient/{token}")
    assert portal.status_code == 200
    assert portal.json()["payment_status"] == "upcoming"
    assert "meet.google.com" in portal.json()["meeting_link"]


def test_unpaid_30min_hold_expires_and_late_payment_triggers_refund_flow(client, isolated_db):
    fo = _login(client, "devika@sreerudra.in")
    fh = {"Authorization": f"Bearer {fo}"}

    first = client.post(
        "/api/v1/payments/links",
        headers=fh,
        json={"branch_id": "br-alappuzha", "doctor_id": "doc-amritha", "lead_id": "lead-1001", "patient_name": "First Payer", "country": "India", "date": "2026-12-21", "time_label": "11:00"},
    ).json()
    first_apt_id = first["appointment_id"]
    first_order_id = first["payment"]["provider_order_id"]

    # Force expiry timestamp into the past
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=35)).isoformat()
    conn = get_connection(str(isolated_db))
    conn.execute("UPDATE appointments SET held_until = ? WHERE id = ?", (past_iso, first_apt_id))
    conn.commit()
    conn.close()

    # Expire holds releases slot and opens follow-up task
    exp = client.post("/api/v1/payments/expire-holds", headers=fh)
    assert exp.status_code == 200
    assert first_apt_id in exp.json()["released_appointment_ids"]

    # Second patient grabs the freed 11:00 slot
    second = client.post(
        "/api/v1/appointments/hold",
        headers=fh,
        json={"branch_id": "br-alappuzha", "doctor_id": "doc-amritha", "patient_name": "Second Patient", "date": "2026-12-21", "time_label": "11:00"},
    )
    assert second.status_code == 201

    # Late webhook arrives for first patient -> NEVER double books; flags refund_requested
    raw = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_late_1", "order_id": first_order_id}}}}).encode("utf-8")
    late = client.post(
        "/hooks/razorpay",
        headers={"X-Razorpay-Signature": _sign(raw, settings.razorpay_webhook_secret), "X-Razorpay-Event-Id": "evt_late_1", "Content-Type": "application/json"},
        content=raw,
    )
    assert late.status_code == 200
    assert late.json()["status"] == "refund_requested"
    assert late.json()["late_payment_conflict"] is True


def test_refund_roles_and_offline_payment_and_patient_opt_out(client):
    fo = _login(client, "devika@sreerudra.in")
    bm = _login(client, "meera@sreerudra.in")
    mgmt = _login(client, "mgmt@sreerudra.in")

    # Only branch_manager can record offline payment
    assert client.post("/api/v1/payments/oc-2/offline", headers={"Authorization": f"Bearer {fo}"}, json={"note": "UPI"}).status_code == 403
    off = client.post("/api/v1/payments/oc-2/offline", headers={"Authorization": f"Bearer {bm}"}, json={"note": "Paid at desk"})
    assert off.status_code == 200
    assert off.json()["payment"]["status"] == "upcoming"

    # Refund approval restricted to management
    client.post("/api/v1/payments/oc-2/refund-request", headers={"Authorization": f"Bearer {fo}"}, json={"reason": "Rescheduled offline"})
    assert client.post("/api/v1/payments/oc-2/refund-approve", headers={"Authorization": f"Bearer {bm}"}).status_code == 403
    app_res = client.post("/api/v1/payments/oc-2/refund-approve", headers={"Authorization": f"Bearer {mgmt}"})
    assert app_res.status_code == 200
    assert app_res.json()["payment"]["status"] == "refunded"

    # Public patient upload + STOP opt-out
    up = client.post("/api/v1/public/patient/demo/documents", json={"filename": "mri_spine.pdf"})
    assert up.status_code == 201
    assert "mri_spine.pdf" in up.json()["documents"]
    stop = client.post("/api/v1/public/patient/demo/opt-out")
    assert stop.status_code == 200
    assert stop.json()["opted_out"] is True


def test_gst_invoice_sequence_pdf_and_3_retry_dunning(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    plat = _login(client, "support@marketbytes.in")
    mh = {"Authorization": f"Bearer {mgmt}"}
    ph = {"Authorization": f"Bearer {plat}"}

    # Usage meter shows >=80% warning from seeded 1210/1500 min
    bill = client.get("/api/v1/billing", headers=mh).json()
    assert bill["meters"]["ai_minutes"]["warning_80_pct"] is True

    # Generate SR-2026-002: 45000 + 18% GST (8100) = 53100
    inv2 = client.post("/api/v1/billing/invoices/generate", headers=ph, json={"period": "Dec 2026", "financial_year": 2026}).json()["invoice"]
    assert inv2["invoice_no"] == "SR-2026-002"
    assert inv2["taxable_inr"] == 45000.0
    assert inv2["gst_inr"] == 8100.0
    assert inv2["total_inr"] == 53100.0

    # PDF downloadable
    pdf = client.get(f"/api/v1/billing/invoices/{inv2['id']}/pdf", headers=mh)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-1.4")

    # 3 failed retries suspend subscription while keeping call & lead data intact
    for attempt in (1, 2):
        r = client.post("/api/v1/billing/dunning/record-failure", headers=ph, json={"invoice_id": inv2["id"]}).json()
        assert r["attempt"] == attempt
        assert r["subscription_status"] == "past_due"

    r3 = client.post("/api/v1/billing/dunning/record-failure", headers=ph, json={"invoice_id": inv2["id"]}).json()
    assert r3["attempt"] == 3
    assert r3["subscription_status"] == "suspended"

    # Data preserved after suspension
    assert len(client.get("/api/v1/leads", headers=mh).json()["items"]) >= 1
