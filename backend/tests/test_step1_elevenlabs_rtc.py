import json

import httpx

from app.core.config import settings
from app.integrations.elevenlabs.live_provider import ElevenLabsVoiceProvider
from app.main import app
from app.modules.voice.rtc_router import get_elevenlabs_rtc_client


def _login(client, email: str, password: str = "Sreerudra@2026") -> str:
    res = client.post("/api/v1/auth/login", json={"email_or_phone": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    if data["mfa_required"]:
        mfa = client.post("/api/v1/auth/mfa", json={"mfa_token": data["mfa_token"], "code": "123456"})
        assert mfa.status_code == 200, mfa.text
        return mfa.json()["access_token"]
    return data["access_token"]


def test_rich_demo_seed_populates_all_modules(client):
    token = _login(client, "mgmt@sreerudra.in")
    headers = {"Authorization": f"Bearer {token}"}

    leads = client.get("/api/v1/leads", headers=headers).json()["items"]
    assert len(leads) >= 6
    assert any(l["id"] == "lead-1002" and l["stage"] == "booked" for l in leads)

    calls = client.get("/api/v1/calls", headers=headers).json()["items"]
    assert len(calls) >= 4
    assert any(c["flagged_for_kb"] for c in calls)

    appts = client.get("/api/v1/appointments", headers=headers).json()["items"]
    assert len(appts) >= 4

    admissions = client.get("/api/v1/admissions", headers=headers).json()["items"]
    assert len(admissions) >= 3

    follow_ups = client.get("/api/v1/follow-ups", headers=headers).json()["items"]
    assert len(follow_ups) >= 2

    feedback = client.get("/api/v1/feedback", headers=headers).json()["items"]
    assert len(feedback) >= 2
    assert any(f["rating"] <= 2 and f["promos_paused"] for f in feedback)


def test_signed_url_auth_and_missing_key_error(client, monkeypatch):
    # Unauthenticated blocked
    assert client.get("/api/v1/ai/signed-url").status_code == 401

    # Marketing role cannot start voice tests
    mkt_token = _login(client, "kiran@sreerudra.in")
    assert (
        client.get("/api/v1/ai/signed-url", headers={"Authorization": f"Bearer {mkt_token}"}).status_code
        == 403
    )

    # Management gets clean setup hint when ELEVENLABS_API_KEY is empty
    monkeypatch.setattr(settings, "elevenlabs_api_key", "")
    monkeypatch.setattr(settings, "elevenlabs_agent_id", "")
    mgmt_token = _login(client, "mgmt@sreerudra.in")
    res = client.get("/api/v1/ai/signed-url", headers={"Authorization": f"Bearer {mgmt_token}"})
    assert res.status_code == 400
    assert res.json()["code"] == "ELEVENLABS_NOT_CONFIGURED"


def test_signed_url_and_sync_agent_with_mock_elevenlabs(client, monkeypatch):
    captured: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else None
        captured.append((request.method, request.url.path, body))
        if request.url.path == "/v1/convai/conversation/get-signed-url":
            assert request.headers["xi-api-key"] == "el_test_secret_key"
            return httpx.Response(200, json={"signed_url": "wss://api.elevenlabs.io/v1/convai/conversation?token=mock"})
        if request.url.path == "/v1/convai/tools":
            name = body["tool_config"]["name"]
            return httpx.Response(200, json={"id": f"tool_{name}"})
        if request.url.path == "/v1/convai/agents/create":
            return httpx.Response(200, json={"agent_id": "agent_asha_test_01"})
        if request.url.path.startswith("/v1/convai/agents/"):
            return httpx.Response(200, json={"agent_id": "agent_asha_test_01"})
        return httpx.Response(200, json={"ok": True})

    provider = ElevenLabsVoiceProvider("el_test_secret_key", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(settings, "elevenlabs_api_key", "el_test_secret_key")
    monkeypatch.setattr(settings, "elevenlabs_agent_id", "agent_asha_test_01")
    app.dependency_overrides[get_elevenlabs_rtc_client] = lambda: provider
    try:
        mgmt_token = _login(client, "mgmt@sreerudra.in")
        headers = {"Authorization": f"Bearer {mgmt_token}"}

        signed_res = client.get("/api/v1/ai/signed-url?branch_id=br-alappuzha", headers=headers)
        assert signed_res.status_code == 200, signed_res.text
        signed_data = signed_res.json()
        assert signed_data["signed_url"].startswith("wss://api.elevenlabs.io/")
        assert "time_greeting_ml" in signed_data["dynamic_variables"]
        assert "el_test_secret_key" not in json.dumps(signed_data)

        # First sync with empty ELEVENLABS_AGENT_ID -> registers 6 webhook tools + creates agent
        monkeypatch.setattr(settings, "elevenlabs_agent_id", "")
        sync_res = client.post(
            "/api/v1/ai/sync-agent",
            headers=headers,
            json={
                "branch_id": "br-alappuzha",
                "agent_id": "",
                "public_base_url": "https://demo-tunnel.trycloudflare.com",
                "agent_secret": "dev-agent-secret-alappuzha",
            },
        )
        assert sync_res.status_code == 200, sync_res.text
        sync_data = sync_res.json()
        assert sync_data["action"] == "created"
        assert sync_data["agent_id"] == "agent_asha_test_01"
        assert len(sync_data["tool_ids"]) == 6

        agent_create_payload = next(b for m, p, b in captured if m == "POST" and p == "/v1/convai/agents/create")
        assert agent_create_payload["conversation_config"]["tts"]["model_id"] == "eleven_v4_turbo"
        assert agent_create_payload["conversation_config"]["agent"]["language"] == "ml"
        assert "ആശ" in agent_create_payload["conversation_config"]["agent"]["first_message"]
        assert len(agent_create_payload["conversation_config"]["agent"]["prompt"]["tool_ids"]) == 6
    finally:
        app.dependency_overrides.clear()
