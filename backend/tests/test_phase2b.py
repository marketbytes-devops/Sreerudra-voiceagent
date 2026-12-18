from datetime import datetime, timedelta, timezone

from app.modules.identity.router import router as _id  # noqa: F401


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_phone_dedup_and_family_patients(client):
    token = _login(client, "devika@sreerudra.in")
    headers = {"Authorization": f"Bearer {token}"}

    # Same phone +919847122310 as seeded Lakshmi Amma attaches lead_touches instead of creating duplicate open lead
    repeat = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "name": "Lakshmi Amma",
            "phone": "9847122310",
            "branch_id": "br-alappuzha",
            "source": "website",
            "concern": "Asking about OP timings",
        },
    )
    assert repeat.status_code == 201, repeat.text
    assert repeat.json()["deduplicated"] is True
    assert repeat.json()["lead"]["id"] == "lead-1001"
    assert len(repeat.json()["lead"]["timeline"]) >= 2

    # Different family member (Spouse Rajesh) under same phone creates a new patient and separate open lead
    family = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "name": "Lakshmi Amma",
            "patient_name": "Rajesh Nair",
            "relation": "Spouse",
            "phone": "+91 98471 22310",
            "branch_id": "br-alappuzha",
            "source": "walk_in",
            "concern": "Knee pain consultation",
        },
    )
    assert family.status_code == 201, family.text
    assert family.json()["deduplicated"] is False
    assert family.json()["lead"]["id"] != "lead-1001"
    assert len(family.json()["lead"]["patients"]) == 2


def test_open_lead_and_close_reason_constraints(client):
    token = _login(client, "devika@sreerudra.in")
    headers = {"Authorization": f"Bearer {token}"}

    no_next = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "name": "Meenu",
            "phone": "+91 98470 55111",
            "branch_id": "br-alappuzha",
            "next_action": "   ",
        },
    )
    assert no_next.status_code == 422

    bad_close = client.post(
        "/api/v1/leads/lead-1001/close",
        headers=headers,
        json={"close_reason": ""},
    )
    assert bad_close.status_code == 422

    bad_other = client.post(
        "/api/v1/leads/lead-1001/close",
        headers=headers,
        json={"close_reason": "OTHER", "close_note": ""},
    )
    assert bad_other.status_code == 422

    ok_close = client.post(
        "/api/v1/leads/lead-1001/close",
        headers=headers,
        json={"close_reason": "OTHER", "close_note": "Travelling abroad until March"},
    )
    assert ok_close.status_code == 200
    assert ok_close.json()["lead"]["stage"] == "lost"


def test_marketing_role_masks_phone_and_blocks_export(client):
    mkt_token = _login(client, "kiran@sreerudra.in")
    headers = {"Authorization": f"Bearer {mkt_token}"}

    leads_res = client.get("/api/v1/leads", headers=headers)
    assert leads_res.status_code == 200
    phone = leads_res.json()["items"][0]["phone"]
    assert "••••" in phone

    export_res = client.get("/api/v1/leads/export", headers=headers)
    assert export_res.status_code == 403


def test_double_booking_conflict(client):
    token = _login(client, "devika@sreerudra.in")
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "branch_id": "br-alappuzha",
        "doctor_id": "doc-amritha",
        "lead_id": "lead-1001",
        "patient_name": "Lakshmi Amma",
        "date": "2027-01-12",
        "time_label": "10:00",
        "mode": "in_person",
    }
    first = client.post("/api/v1/appointments/hold", headers=headers, json=payload)
    assert first.status_code == 201, first.text

    second = client.post("/api/v1/appointments/hold", headers=headers, json=payload)
    assert second.status_code == 409
    assert second.json()["code"] == "SLOT_TAKEN"
    assert "10:00" not in second.json()["details"]["alternative_slots"]

    confirm = client.post(
        "/api/v1/appointments/confirm",
        headers=headers,
        json={"appointment_id": first.json()["appointment"]["id"]},
    )
    assert confirm.status_code == 200
    assert confirm.json()["appointment"]["status"] == "confirmed"


def test_kochi_opening_soon_guard(client):
    token = _login(client, "mgmt@sreerudra.in")
    headers = {"Authorization": f"Bearer {token}"}

    avail = client.get(
        "/api/v1/availability?branch_id=br-kochi&doctor_id=doc-amritha&date=2026-12-10",
        headers=headers,
    )
    assert avail.status_code == 200
    assert avail.json()["branch_status"] == "opening_soon"
    assert avail.json()["bookable"] is False

    kochi_lead = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "name": "Arun Kochi",
            "phone": "+91 98470 77889",
            "branch_id": "br-kochi",
            "source": "website",
            "concern": "Waitlist for Kochi opening",
        },
    )
    assert kochi_lead.status_code == 201

    hold_kochi = client.post(
        "/api/v1/appointments/hold",
        headers=headers,
        json={
            "branch_id": "br-kochi",
            "doctor_id": "doc-amritha",
            "patient_name": "Arun Kochi",
            "date": "2026-12-10",
            "time_label": "10:00",
        },
    )
    assert hold_kochi.status_code == 409
    assert hold_kochi.json()["code"] == "BRANCH_NOT_OPEN"


def test_stop_opt_out_blocks_outbound(client):
    token = _login(client, "devika@sreerudra.in")
    headers = {"Authorization": f"Bearer {token}"}

    opt = client.post("/api/v1/leads/lead-1001/opt-out", headers=headers)
    assert opt.status_code == 200
    assert opt.json()["lead"]["opted_out"] is True

    wa = client.post("/api/v1/conversations/conv-1001/messages", headers=headers, json={"body": "Reminder", "automated": True})
    assert wa.status_code == 409
    assert wa.json()["code"] == "CONTACT_OPTED_OUT"

    call = client.post("/api/v1/calls/click-to-call", headers=headers, json={"lead_id": "lead-1001"})
    assert call.status_code == 409
    assert call.json()["code"] == "CONTACT_OPTED_OUT"


def test_doctor_leave_and_kb_workflow_and_routing_guard(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    fo = _login(client, "devika@sreerudra.in")
    mgmt_h = {"Authorization": f"Bearer {mgmt}"}
    fo_h = {"Authorization": f"Bearer {fo}"}

    # Hold booking then approve leave for that day -> lists affected booking
    ist_today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    days_ahead = (5 - ist_today.weekday()) % 7 or 7
    future_sat = (ist_today + timedelta(days=days_ahead)).isoformat()

    hold_res = client.post(
        "/api/v1/appointments/hold",
        headers=fo_h,
        json={"branch_id": "br-alappuzha", "doctor_id": "doc-amritha", "patient_name": "Rema", "date": future_sat, "time_label": "11:00"},
    )
    assert hold_res.status_code == 201, hold_res.text
    lv = client.post("/api/v1/doctors/leaves", headers=mgmt_h, json={"doctor_id": "doc-amritha", "date": future_sat, "reason": "CME"})
    assert lv.status_code == 201
    approve = client.post(f"/api/v1/doctors/leaves/{lv.json()['leave']['id']}/approve", headers=mgmt_h)
    assert approve.status_code == 200
    assert len(approve.json()["affected_appointments"]) == 1

    # Clearing front_desk_phone blocks Staff only routing
    client.patch("/api/v1/branches/br-alappuzha", headers=mgmt_h, json={"front_desk_phone": ""})
    bad_route = client.put(
        "/api/v1/branches/br-alappuzha/routing",
        headers=mgmt_h,
        json={"windows": [{"window": "08:00-20:00", "mode": "Staff only"}]},
    )
    assert bad_route.status_code == 422
    assert bad_route.json()["code"] == "FRONT_DESK_PHONE_REQUIRED"

    # KB draft -> submit -> approve -> publish
    kb = client.post("/api/v1/kb", headers=fo_h, json={"title": "Shirodhara prep", "content": "Avoid heavy meals 2h prior."})
    assert kb.status_code == 201
    kb_id = kb.json()["item"]["id"]
    assert client.post(f"/api/v1/kb/{kb_id}/submit", headers=mgmt_h).json()["status"] == "in_review"
    assert client.post(f"/api/v1/kb/{kb_id}/approve", headers=mgmt_h).json()["status"] == "approved"
    assert client.post(f"/api/v1/kb/{kb_id}/publish", headers=mgmt_h).json()["status"] == "published"
