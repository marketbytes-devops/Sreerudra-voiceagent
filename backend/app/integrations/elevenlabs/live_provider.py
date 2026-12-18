"""Real ElevenLabs Conversational AI & Voice Cloning adapter implementing VoiceProvider."""

from typing import Any

import httpx

from app.core.config import settings
from app.integrations.elevenlabs.mock_provider import MockVoiceProvider
from app.integrations.elevenlabs.prompts import (
    DEFAULT_FIRST_MESSAGE,
    V1_ELEVENLABS_CONFIG,
    build_receptionist_system_prompt,
)
from app.integrations.voice_provider import VoiceProvider

ELEVENLABS_API_BASE = "https://api.elevenlabs.io/v1"


def build_asha_tool_definitions(public_base_url: str, agent_secret: str) -> list[dict[str, Any]]:
    base = public_base_url.rstrip("/")
    headers = {"X-Agent-Secret": agent_secret, "Content-Type": "application/json"}
    specs = [
        (
            "check_availability",
            "Check open doctor consultation slots for a date, branch, or doctor.",
            {
                "type": "object",
                "properties": {
                    "doctor_name": {"type": "string", "description": "Optional doctor name, e.g. Dr. Amritha R. S. (leave blank to auto-match by symptom)"},
                    "date_time": {"type": "string", "description": "Requested IST date YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS (e.g. 2026-12-16T10:00:00)"},
                    "branch": {"type": "string", "description": "Preferred branch: Alappuzha or Thiruvananthapuram"},
                    "treatment_type": {"type": "string", "description": "Health concern or specialty"},
                },
                "required": ["date_time"],
            },
        ),
        (
            "book_appointment",
            "Book and confirm a consultation slot after problem, branch, and slot confirmation.",
            {
                "type": "object",
                "properties": {
                    "patient_name": {"type": "string", "description": "Full name of patient"},
                    "patient_age": {"type": "string", "description": "Age in years"},
                    "patient_phone": {"type": "string", "description": "Phone number with country code"},
                    "appointment_time": {"type": "string", "description": "ISO date/time of chosen slot, e.g. 2026-12-16T10:00:00"},
                    "doctor_name": {"type": "string", "description": "Optional chosen doctor name (auto-matched by symptom if omitted)"},
                    "branch": {"type": "string", "description": "Preferred branch: Alappuzha or Thiruvananthapuram"},
                    "treatment_type": {"type": "string", "description": "Health concern or therapy"},
                    "notes": {"type": "string", "description": "Preferred branch and symptoms"},
                },
                "required": ["patient_name", "patient_phone", "appointment_time"],
            },
        ),
        (
            "find_appointment",
            "Find existing bookings by confirmation code (AYUR-xxxx) or phone number.",
            {
                "type": "object",
                "properties": {
                    "patient_phone": {"type": "string", "description": "Registered phone number"},
                    "patient_name": {"type": "string", "description": "Patient name"},
                    "confirmation_code": {"type": "string", "description": "Confirmation ID e.g. AYUR-4812"},
                },
            },
        ),
        (
            "reschedule_appointment",
            "Move an existing appointment to a new date/time.",
            {
                "type": "object",
                "properties": {
                    "appointment_id": {"type": "string", "description": "Appointment UUID if known"},
                    "patient_phone": {"type": "string", "description": "Patient phone number"},
                    "new_appointment_time": {"type": "string", "description": "New ISO datetime"},
                    "doctor_name": {"type": "string", "description": "Optional doctor name"},
                },
                "required": ["new_appointment_time"],
            },
        ),
        (
            "cancel_appointment",
            "Cancel an existing appointment after explicit caller confirmation.",
            {
                "type": "object",
                "properties": {
                    "appointment_id": {"type": "string", "description": "Appointment UUID if known"},
                    "patient_phone": {"type": "string", "description": "Patient phone number"},
                    "reason": {"type": "string", "description": "Cancellation reason"},
                },
            },
        ),
        (
            "escalate_to_staff",
            "Create a staff callback or urgent medical escalation ticket.",
            {
                "type": "object",
                "properties": {
                    "patient_name": {"type": "string", "description": "Caller name"},
                    "patient_phone": {"type": "string", "description": "Callback phone"},
                    "branch": {"type": "string", "description": "Preferred branch"},
                    "reason": {"type": "string", "description": "Emergency or query details"},
                    "urgency": {"type": "string", "description": "normal or emergency"},
                },
                "required": ["reason"],
            },
        ),
    ]
    return [
        {
            "tool_config": {
                "type": "webhook",
                "name": name,
                "description": description,
                "api_schema": {
                    "url": f"{base}/agent/tools/{name}",
                    "method": "POST",
                    "request_headers": headers,
                    "request_body_schema": body_schema,
                },
            }
        }
        for name, description, body_schema in specs
    ]


def build_asha_agent_payload(
    *,
    clinic_name: str,
    knowledge_base: str,
    clinic_id: str | None = None,
    voice_id: str | None = None,
    tool_ids: list[str] | None = None,
) -> dict[str, Any]:
    tts = dict(V1_ELEVENLABS_CONFIG["tts"])
    if voice_id:
        tts["voice_id"] = voice_id
    prompt_cfg: dict[str, Any] = {
        "prompt": build_receptionist_system_prompt(clinic_name, knowledge_base, clinic_id=clinic_id),
        "llm": "gemini-2.5-flash",
        "temperature": 0.2,
    }
    if tool_ids:
        prompt_cfg["tool_ids"] = tool_ids
    return {
        "name": f"{clinic_name} - Asha AI Receptionist",
        "tags": ["sreerudra", "malayalam", "english", "receptionist"],
        "conversation_config": {
            "agent": {
                "first_message": DEFAULT_FIRST_MESSAGE,
                "language": V1_ELEVENLABS_CONFIG["agent"]["language"],
                "disable_first_message_interruptions": V1_ELEVENLABS_CONFIG["agent"]["disable_first_message_interruptions"],
                "prompt": prompt_cfg,
            },
            "tts": tts,
            "turn": dict(V1_ELEVENLABS_CONFIG["turn"]),
        },
    }


class ElevenLabsVoiceProvider(VoiceProvider):
    def __init__(
        self,
        api_key: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = api_key or settings.elevenlabs_api_key
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {"xi-api-key": self.api_key}

    async def create_voice(
        self,
        name: str,
        sample_bytes: bytes,
        filename: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(transport=self._transport, timeout=30.0) as client:
            res = await client.post(
                f"{ELEVENLABS_API_BASE}/voices/add",
                headers=self._headers(),
                data={"name": name, "description": "Consented Sreerudra hospital staff voice"},
                files={"files": (filename, sample_bytes, "audio/mpeg")},
            )
            res.raise_for_status()
            payload = res.json()
            return {"provider": "elevenlabs", "provider_voice_id": payload["voice_id"], "name": name}

    async def delete_voice(self, provider_voice_id: str) -> None:
        if not provider_voice_id or provider_voice_id.startswith(("mock_", "lib_")):
            return
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.delete(
                f"{ELEVENLABS_API_BASE}/voices/{provider_voice_id}",
                headers=self._headers(),
            )
            res.raise_for_status()

    async def set_agent_voice(self, provider_agent_id: str, provider_voice_id: str) -> None:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.patch(
                f"{ELEVENLABS_API_BASE}/convai/agents/{provider_agent_id}",
                headers=self._headers(),
                json={
                    "conversation_config": {
                        "tts": V1_ELEVENLABS_CONFIG["tts"] | {"voice_id": provider_voice_id},
                        "agent": V1_ELEVENLABS_CONFIG["agent"],
                        "turn": V1_ELEVENLABS_CONFIG["turn"],
                    }
                },
            )
            res.raise_for_status()

    async def sync_knowledge(self, provider_agent_id: str, entries: list[dict[str, Any]]) -> None:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{ELEVENLABS_API_BASE}/convai/agents/{provider_agent_id}/knowledge-base",
                headers=self._headers(),
                json={"entries": entries},
            )
            res.raise_for_status()

    async def start_outbound_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{ELEVENLABS_API_BASE}/convai/sip-trunk/outbound-call",
                headers=self._headers(),
                json=payload,
            )
            res.raise_for_status()
            return res.json()

    async def get_signed_conversation_url(self, agent_id: str) -> str:
        async with httpx.AsyncClient(transport=self._transport, timeout=15.0) as client:
            res = await client.get(
                f"{ELEVENLABS_API_BASE}/convai/conversation/get-signed-url",
                headers=self._headers(),
                params={"agent_id": agent_id},
            )
            res.raise_for_status()
            data = res.json()
            return str(data["signed_url"])

    async def register_webhook_tools(self, public_base_url: str, agent_secret: str) -> list[str]:
        tool_ids: list[str] = []
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            for tool_payload in build_asha_tool_definitions(public_base_url, agent_secret):
                res = await client.post(
                    f"{ELEVENLABS_API_BASE}/convai/tools",
                    headers=self._headers(),
                    json=tool_payload,
                )
                res.raise_for_status()
                tool_id = res.json().get("id") or res.json().get("tool_id")
                if tool_id:
                    tool_ids.append(str(tool_id))
        return tool_ids

    async def create_or_update_agent(
        self,
        *,
        clinic_name: str,
        knowledge_base: str,
        clinic_id: str | None = None,
        agent_id: str | None = None,
        voice_id: str | None = None,
        public_base_url: str | None = None,
        agent_secret: str | None = None,
    ) -> dict[str, Any]:
        tool_ids: list[str] = []
        if public_base_url and agent_secret:
            tool_ids = await self.register_webhook_tools(public_base_url, agent_secret)

        payload = build_asha_agent_payload(
            clinic_name=clinic_name,
            knowledge_base=knowledge_base,
            clinic_id=clinic_id,
            voice_id=voice_id or settings.elevenlabs_voice_id or None,
            tool_ids=tool_ids or None,
        )
        async with httpx.AsyncClient(transport=self._transport, timeout=30.0) as client:
            if agent_id:
                res = await client.patch(
                    f"{ELEVENLABS_API_BASE}/convai/agents/{agent_id}",
                    headers=self._headers(),
                    json=payload,
                )
                res.raise_for_status()
                data = res.json()
                return {"agent_id": data.get("agent_id") or agent_id, "action": "updated", "tool_ids": tool_ids}

            res = await client.post(
                f"{ELEVENLABS_API_BASE}/convai/agents/create",
                headers=self._headers(),
                json=payload,
            )
            res.raise_for_status()
            data = res.json()
            return {"agent_id": data["agent_id"], "action": "created", "tool_ids": tool_ids}


def get_voice_provider() -> VoiceProvider:
    if settings.voice_provider_mode == "elevenlabs" and settings.elevenlabs_api_key:
        return ElevenLabsVoiceProvider(settings.elevenlabs_api_key)
    return MockVoiceProvider()
