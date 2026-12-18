"""Exotel telephony adapter (click-to-call, Voicebot applet response, TRAI metadata)."""

from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import settings


class ExotelClient:
    def __init__(
        self,
        sid: str | None = None,
        api_key: str | None = None,
        api_token: str | None = None,
        subdomain: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.sid = sid or settings.exotel_sid
        self.api_key = api_key or settings.exotel_api_key
        self.api_token = api_token or settings.exotel_api_token
        self.subdomain = subdomain or settings.exotel_subdomain
        self._transport = transport

    async def initiate_click_to_call(
        self,
        *,
        from_number: str,
        to_number: str,
        caller_id: str,
        status_callback_url: str,
    ) -> dict[str, Any]:
        url = f"https://{self.subdomain}/v1/Accounts/{self.sid}/Calls/connect.json"
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                url,
                auth=(self.api_key, self.api_token),
                data={
                    "From": from_number,
                    "To": to_number,
                    "CallerId": caller_id,
                    "StatusCallback": status_callback_url,
                },
            )
            res.raise_for_status()
            return res.json()

    @staticmethod
    def build_voicebot_ws_url(base_wss_url: str, *, branch_id: str, call_session_id: str) -> str:
        qs = urlencode({"branch_id": branch_id, "call_session_id": call_session_id})
        return f"{base_wss_url}?{qs}"
