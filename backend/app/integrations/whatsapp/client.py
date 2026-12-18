"""Meta Cloud API WhatsApp client (MarketBytes Meta Tech Provider, no BSP)."""

import hashlib
import hmac
import json
from typing import Any

import httpx

from app.core.config import settings
from app.core.security import decrypt_secret

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


def verify_meta_hub_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Verify X-Hub-Signature-256 header ('sha256=<hex>') from Meta webhooks."""
    if not app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


class WhatsAppCloudClient:
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def exchange_embedded_signup_code(
        self,
        *,
        code: str,
        app_id: str,
        app_secret: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.get(
                f"{GRAPH_API_BASE}/oauth/access_token",
                params={"client_id": app_id, "client_secret": app_secret, "code": code},
            )
            res.raise_for_status()
            return res.json()

    async def send_template_message(
        self,
        *,
        phone_number_id: str,
        access_token: str,
        to_phone_e164: str,
        template_name: str,
        language_code: str = "ml",
        body_params: list[str] | None = None,
    ) -> dict[str, Any]:
        components = []
        if body_params:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": p} for p in body_params],
                }
            )
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{GRAPH_API_BASE}/{phone_number_id}/messages",
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": to_phone_e164.lstrip("+"),
                    "type": "template",
                    "template": {
                        "name": template_name,
                        "language": {"code": language_code},
                        "components": components,
                    },
                },
            )
            res.raise_for_status()
            return res.json()

    async def send_text_message(
        self,
        *,
        phone_number_id: str,
        access_token: str,
        to_phone_e164: str,
        body_text: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{GRAPH_API_BASE}/{phone_number_id}/messages",
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": to_phone_e164.lstrip("+"),
                    "type": "text",
                    "text": {"preview_url": False, "body": body_text},
                },
            )
            res.raise_for_status()
            return res.json()


async def dispatch_whatsapp_message(
    conn: Any,
    *,
    tenant_id: str,
    to_phone_e164: str,
    body_text: str | None = None,
    template_name: str | None = None,
    language_code: str = "ml",
    body_params: list[str] | None = None,
    client: WhatsAppCloudClient | None = None,
) -> dict[str, Any]:
    """Dispatch outbound WhatsApp message via live Meta Graph API when configured, else log locally."""
    row = conn.execute(
        "SELECT config_enc FROM integrations WHERE tenant_id = ? AND provider = 'whatsapp'",
        (tenant_id,),
    ).fetchone()
    phone_number_id = ""
    access_token = settings.whatsapp_access_token.strip()
    if row and row["config_enc"]:
        try:
            cfg = json.loads(decrypt_secret(row["config_enc"]) or "{}")
            phone_number_id = str(cfg.get("phone_number_id") or "").strip()
            access_token = str(cfg.get("access_token") or access_token).strip()
        except Exception:
            pass

    if not (phone_number_id and access_token):
        return {"dispatched": False, "mode": "local_logged", "reason": "whatsapp_credentials_unconfigured"}

    wa_client = client or WhatsAppCloudClient()
    try:
        if template_name:
            res = await wa_client.send_template_message(
                phone_number_id=phone_number_id,
                access_token=access_token,
                to_phone_e164=to_phone_e164,
                template_name=template_name,
                language_code=language_code,
                body_params=body_params,
            )
        else:
            res = await wa_client.send_text_message(
                phone_number_id=phone_number_id,
                access_token=access_token,
                to_phone_e164=to_phone_e164,
                body_text=body_text or "",
            )
        return {"dispatched": True, "mode": "meta_graph_api", "response": res}
    except Exception as exc:
        return {"dispatched": False, "mode": "meta_graph_error", "error": str(exc)}
