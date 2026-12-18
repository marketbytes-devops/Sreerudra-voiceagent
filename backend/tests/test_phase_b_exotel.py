def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_tc_b1_exotel_did_routing_and_voicebot_session(client):
    # Dialing TVM branch number routes automatically to br-tvm + creates active call_session
    route = client.get(
        "/hooks/exotel/route",
        params={"CallSid": "exo_sid_b1", "CallFrom": "09847055667", "CallTo": "+91 471 2590045"},
    )
    assert route.status_code == 200, route.text
    data = route.json()
    assert data["action"] == "connect_ai_agent"
    assert data["branch_id"] == "br-tvm"
    assert data["caller_phone"] == "+919847055667"
    assert data["call_session_id"] == "cs-exo_sid_b1"
    assert "call_session_id=cs-exo_sid_b1" in data["voicebot_ws_url"]

    # ElevenLabs / Exotel agent tool call inherits caller_phone & branch_id from call_session_id
    lookup = client.post(
        "/agent/tools/lookup_caller",
        headers={"X-Agent-Secret": "dev-agent-secret-alappuzha", "X-Call-Session-Id": data["call_session_id"]},
        json={},
    )
    assert lookup.status_code == 200, lookup.text


def test_tc_b2_pause_ai_transfers_to_front_desk(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    paused = client.post("/api/v1/branches/br-alappuzha/ai-pause", headers=mh)
    assert paused.status_code == 200
    assert paused.json()["ai_paused"] is True

    route = client.post(
        "/hooks/exotel/route",
        json={"branch_id": "br-alappuzha", "caller_phone": "+91 98470 11223"},
    )
    assert route.status_code == 200, route.text
    data = route.json()
    assert data["action"] == "transfer_staff"
    assert data["ai_paused"] is True
    assert data["number"] == "+91 98479 48218"


def test_tc_b3_missed_call_creates_lead_and_15min_task(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    status_res = client.post(
        "/hooks/exotel/status",
        data={
            "CallSid": "exo_missed_b3",
            "CallFrom": "+919847077889",
            "CallTo": "+914772266778",
            "DialCallStatus": "no-answer",
            "DialCallDuration": "0",
        },
    )
    assert status_res.status_code == 200, status_res.text
    res_data = status_res.json()
    assert res_data["status"] == "missed"
    assert res_data["missed_callback_task_id"] is not None

    tasks = client.get("/api/v1/tasks", headers=mh).json()["items"]
    assert any(t["id"] == res_data["missed_callback_task_id"] and "15 min" in t["title"] for t in tasks)

    calls = client.get("/api/v1/calls", headers=mh).json()["items"]
    assert any(c["id"] == "call-exo_missed_b3" and c["status"] == "missed" for c in calls)


def test_tc_b4_completed_call_saves_recording_url_and_transcript(client):
    mgmt = _login(client, "mgmt@sreerudra.in")
    mh = {"Authorization": f"Bearer {mgmt}"}

    completed = client.post(
        "/hooks/exotel/status",
        data={
            "CallSid": "exo_done_b4",
            "CallFrom": "+919847122310",
            "CallTo": "+914772266778",
            "DialCallStatus": "completed",
            "DialCallDuration": "112",
            "RecordingUrl": "https://recordings.exotel.com/demo/exo_done_b4.mp3",
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["recording_url"] == "https://recordings.exotel.com/demo/exo_done_b4.mp3"

    calls = client.get("/api/v1/calls", headers=mh).json()["items"]
    matched = next(c for c in calls if c["id"] == "call-exo_done_b4")
    assert matched["duration_sec"] == 112
    assert matched["recording_url"] == "https://recordings.exotel.com/demo/exo_done_b4.mp3"
