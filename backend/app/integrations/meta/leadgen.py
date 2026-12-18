"""Meta Lead Ads Graph API client."""

from typing import Any

import httpx

from app.integrations.whatsapp.client import GRAPH_API_BASE


class MetaLeadAdsClient:
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def fetch_lead_details(self, leadgen_id: str, page_access_token: str) -> dict[str, Any]:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.get(
                f"{GRAPH_API_BASE}/{leadgen_id}",
                params={"access_token": page_access_token, "fields": "id,created_time,field_data,form_id"},
            )
            res.raise_for_status()
            return res.json()
