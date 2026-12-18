"""Abstract VoiceProvider interface so the voice AI vendor stays swappable."""

from abc import ABC, abstractmethod
from typing import Any


class VoiceProvider(ABC):
    """Contract implemented by managed voice agent providers (e.g., ElevenLabs)."""

    @abstractmethod
    async def create_voice(
        self,
        name: str,
        sample_bytes: bytes,
        filename: str,
    ) -> dict[str, Any]:
        """Clone a voice from a consented audio sample and return provider metadata."""

    @abstractmethod
    async def delete_voice(self, provider_voice_id: str) -> None:
        """Delete a cloned voice at the provider when consent is revoked."""

    @abstractmethod
    async def set_agent_voice(self, provider_agent_id: str, provider_voice_id: str) -> None:
        """Assign an active voice to a branch agent from the next call."""

    @abstractmethod
    async def sync_knowledge(self, provider_agent_id: str, entries: list[dict[str, Any]]) -> None:
        """Push published Knowledge Base entries to the branch voice agent."""

    @abstractmethod
    async def start_outbound_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Initiate an outbound AI call via telephony + voice provider."""
