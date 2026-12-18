import hashlib
import hmac
import json

from app.core.config import settings


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def _meta_sig(raw: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


def test_tc_c1_meta_leadgen_envelope_routes_and_sends_welcome_whatsapp(client, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_secret", "meta_test_secret_c1")
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "field": "leadgen",
                        "value": {
                            "form_id": "form_alp_panchakarma",
                            "form_name": "Alappuzha Panchakarma Lead Form",
                            "leadgen_id": "lg_meta_901",
                            "field_data": [
                                {"name": "full_name", "values": ["Karthik Varma"]},
                                {"name": "phone_number", "values": ["+919847066778"]},
                                {"name": "concern", "values": ["Panchakarma detox package"]},
                            ],
                        },
                    }
                ]
            }
        ]
    }
    raw = json.dumps(payload).encode("utf-8")

    # Bad signature rejected
    bad = client.post("/hooks/meta/leadgen", headers={"X-Hub-Signature-256": "sha256=bad"}, content=raw)
    assert bad.status_code == 401

    good = client.post("/hooks/meta/leadgen", headers={"X-Hub-Signature-256": _meta_sig(raw, "meta_test_secret_c1")}, content=raw)
    assert good.status_code == 200, good.text
    res_data = good.json()
    assert res_data["branch_id"] == "br-alappuzha"
    assert res_data["routed_to_head_office"] is False
    assert res_data["whatsapp_welcome_sent"] is True

    convs = client.get("/api/v1/conversations", headers=mh).json()["items"]
    karthik_conv = next(c for c in convs if c["id"] == res_data["conversation_id"])
    assert any("ശ്രീരുദ്ര" in m["body"] and m["sender"] == "ai" for m in karthik_conv["messages"])


def test_tc_c2_two_way_whatsapp_inbox_takeover_and_failed_status_task(client, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_secret", "meta_test_secret_c2")
    fo = _login(client, "devika@sreerudra.in")
    fh = {"Authorization": f"Bearer {fo}"}

    inbound_wa = {
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "contacts": [{"profile": {"name": "Deepa Menon"}, "wa_id": "919847033221"}],
                            "messages": [
                                {
                                    "from": "919847033221",
                                    "id": "wamid.in_001",
                                    "type": "text",
                                    "text": {"body": "Do you have slots for Kati Vasti tomorrow?"},
                                }
                            ],
                        },
                    }
                ]
            }
        ]
    }
    raw = json.dumps(inbound_wa).encode("utf-8")
    res = client.post("/hooks/whatsapp", headers={"X-Hub-Signature-256": _meta_sig(raw, "meta_test_secret_c2")}, content=raw)
    assert res.status_code == 200, res.text
    conv_id = res.json()["conversation_id"]
    lead_id = res.json()["lead_id"]

    # Two-way message + AI auto-ack appear in inbox
    convs = client.get("/api/v1/conversations", headers=fh).json()["items"]
    deepa_conv = next(c for c in convs if c["id"] == conv_id)
    assert any(m["sender"] == "patient" and "Kati Vasti" in m["body"] for m in deepa_conv["messages"])
    assert any(m["sender"] == "ai" for m in deepa_conv["messages"])

    # Staff takes over and sends manual reply
    take = client.post(f"/api/v1/conversations/{conv_id}/takeover", headers=fh)
    assert take.status_code == 200
    assert take.json()["handler"] == "staff"

    reply = client.post(f"/api/v1/conversations/{conv_id}/messages", headers=fh, json={"body": "Yes Deepa, 10:30 AM is open.", "automated": False})
    assert reply.status_code == 201

    # Delivery failure webhook creates follow-up task (WA-5)
    failed_status = {
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "statuses": [
                                {
                                    "id": "wamid.out_999",
                                    "recipient_id": "919847033221",
                                    "status": "failed",
                                    "errors": [{"code": 131047, "title": "Re-engagement message required"}],
                                }
                            ]
                        },
                    }
                ]
            }
        ]
    }
    raw_fail = json.dumps(failed_status).encode("utf-8")
    fail_res = client.post("/hooks/whatsapp", headers={"X-Hub-Signature-256": _meta_sig(raw_fail, "meta_test_secret_c2")}, content=raw_fail)
    assert fail_res.status_code == 200
    assert fail_res.json().get("delivery_failure_task_id") is not None

    tasks = client.get("/api/v1/tasks", headers=fh).json()["items"]
    assert any(t["lead_id"] == lead_id and "Failed WhatsApp delivery" in t["title"] for t in tasks)


def test_tc_c3_stop_opts_out_only_matching_contact_and_blocks_outbound(client, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_secret", "")
    fo = _login(client, "devika@sreerudra.in")
    fh = {"Authorization": f"Bearer {fo}"}

    # Send STOP for Ramesh Nair (+91 94472 81901 -> conv-1002)
    stop_res = client.post("/hooks/whatsapp", json={"from_phone": "+919447281901", "text": "STOP"})
    assert stop_res.status_code == 200
    assert stop_res.json()["opted_out"] is True

    # Ramesh's conv-1002 is blocked, while Mathew's conv-1003 stays open
    blocked = client.post("/api/v1/conversations/conv-1002/messages", headers=fh, json={"body": "Hello", "automated": True})
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "CONTACT_OPTED_OUT"

    other_ok = client.post("/api/v1/conversations/conv-1003/messages", headers=fh, json={"body": "Reminder sent", "automated": False})
    assert other_ok.status_code == 201


def test_tc_c4_signed_website_form_creates_lead(client):
    payload = {"name": "Nisha Menon", "phone": "+91 98470 55443", "concern": "Cervical spondylosis", "language": "ml"}
    raw = json.dumps(payload).encode("utf-8")

    missing = client.post("/hooks/web-form", content=raw)
    assert missing.status_code == 401

    sig = hmac.new(b"dev-web-form-secret", raw, hashlib.sha256).hexdigest()
    ok = client.post(
        "/hooks/web-form",
        headers={"X-Web-Api-Key": "dev-web-form-secret", "X-Web-Form-Signature": sig, "Content-Type": "application/json"},
        content=raw,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["lead_id"].startswith("lead-")
