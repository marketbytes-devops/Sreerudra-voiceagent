from typing import Any
from uuid import uuid4

from app.integrations.voice_provider import VoiceProvider


class MockVoiceProvider(VoiceProvider):
    """Local development voice provider until ElevenLabs live keys are wired in Phase 5."""

    async def create_voice(self, name: str, sample_bytes: bytes, filename: str) -> dict[str, Any]:
        return {
            "provider": "mock_elevenlabs",
            "provider_voice_id": f"mock_voice_{uuid4().hex[:8]}",
            "name": name,
            "filename": filename,
            "bytes": len(sample_bytes),
        }

    async def delete_voice(self, provider_voice_id: str) -> None:
        return None

    async def set_agent_voice(self, provider_agent_id: str, provider_voice_id: str) -> None:
        return None

    async def sync_knowledge(self, provider_agent_id: str, entries: list[dict[str, Any]]) -> None:
        return None

    async def start_outbound_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"status": "queued_local", "call_sid": f"mock_call_{uuid4().hex[:8]}"}
