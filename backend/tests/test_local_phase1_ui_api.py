def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_local_phase1_reports_and_campaigns_live_aggregations(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    for slug in ["funnel", "response-time", "compliance", "lost-reasons", "doctor-load", "calls-ai", "payments", "feedback"]:
        res = client.get(f"/api/v1/reports/{slug}", headers=mh)
        assert res.status_code == 200, f"{slug}: {res.text}"
        data = res.json()
        assert data["slug"] == slug
        assert len(data["bars"]) >= 1

    cmp_res = client.get("/api/v1/campaigns", headers=mh)
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["items"]) >= 1


def test_local_phase1_csv_import_followup_voice_upload_and_platform_access(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    # 1. Lead CSV preview then commit (detects duplicate +919847122310, rejects invalid, commits cleanly)
    rows = [
        {"name": "Lakshmi Dup", "phone": "+919847122310", "branch_id": "br-alappuzha", "concern": "Follow-up", "source": "import"},
        {"name": "Fresh CSV Patient", "phone": "+919847099112", "branch_id": "br-alappuzha", "concern": "Arthritis", "source": "import"},
        {"name": "", "phone": "123", "branch_id": "br-alappuzha", "concern": "Bad", "source": "import"},
    ]
    prev = client.post("/api/v1/leads/import", headers=mh, json={"commit": False, "rows": rows})
    assert prev.status_code == 200
    assert prev.json()["duplicate_count"] == 1
    assert len(prev.json()["rejected"]) == 1

    comm = client.post("/api/v1/leads/import", headers=mh, json={"commit": True, "rows": rows})
    assert comm.status_code == 200
    assert comm.json()["created_count"] == 2

    # 2. Doctor / Staff follow-up creation
    fu = client.post(
        "/api/v1/follow-ups",
        headers=mh,
        json={"branch_id": "br-alappuzha", "patient_name": "Fresh CSV Patient", "treatment": "Kati Vasti", "due_at": "2026-12-23"},
    )
    assert fu.status_code == 201
    assert fu.json()["follow_up"]["status"] == "scheduled"

    # 3. Multipart Voice Studio upload with sample audio + consent
    v_up = client.post(
        "/api/v1/voices/upload",
        headers=mh,
        data={
            "name": "Meera Clone",
            "owner_name": "Meera",
            "owner_contact": "+919847010002",
            "consent_proof": "consent.pdf",
            "consent_signed": "true",
        },
        files={"sample_file": ("meera.mp3", b"ID3-fake-audio-sample-bytes-12345", "audio/mpeg")},
    )
    assert v_up.status_code == 201, v_up.text
    assert v_up.json()["voice"]["name"] == "Meera Clone"

    # 4. Platform admin request-access persists
    plat = _login(client, "support@marketbytes.in")
    ph = {"Authorization": f"Bearer {plat}"}
    acc = client.post("/api/v1/platform/tenants/ten-sreerudra/request-access", headers=ph)
    assert acc.status_code == 200
    assert acc.json()["tenant"]["support_access_approved"] is True
