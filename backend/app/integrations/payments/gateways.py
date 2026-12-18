"""Payment gateway adapters for Razorpay Payment Links and PayPal Orders/Webhooks."""

from typing import Any
from uuid import uuid4

import httpx

from app.core.config import settings


class PaymentGatewayClient:
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    @property
    def paypal_base(self) -> str:
        return "https://api-m.sandbox.paypal.com" if settings.paypal_sandbox else "https://api-m.paypal.com"

    async def create_razorpay_link(
        self,
        *,
        amount_inr: float,
        patient_name: str,
        reference_id: str,
        callback_url: str = "",
    ) -> tuple[str, str]:
        if not (settings.razorpay_key_id.strip() and settings.razorpay_key_secret.strip()):
            order_id = f"order_{uuid4().hex[:10]}"
            return order_id, f"https://rzp.io/i/{order_id}"

        payload: dict[str, Any] = {
            "amount": int(round(amount_inr * 100)),
            "currency": "INR",
            "reference_id": reference_id,
            "description": f"Sreerudra Ayurveda Online Consultation - {patient_name}",
            "customer": {"name": patient_name},
        }
        if callback_url:
            payload["callback_url"] = callback_url
            payload["callback_method"] = "get"

        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                "https://api.razorpay.com/v1/payment_links",
                auth=(settings.razorpay_key_id.strip(), settings.razorpay_key_secret.strip()),
                json=payload,
            )
            res.raise_for_status()
            data = res.json()
            order_id = str(data.get("order_id") or data.get("id") or reference_id)
            short_url = str(data.get("short_url") or f"https://rzp.io/i/{order_id}")
            return order_id, short_url

    async def _get_paypal_token(self) -> str:
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{self.paypal_base}/v1/oauth2/token",
                auth=(settings.paypal_client_id.strip(), settings.paypal_client_secret.strip()),
                data={"grant_type": "client_credentials"},
            )
            res.raise_for_status()
            return str(res.json()["access_token"])

    async def create_paypal_order(
        self,
        *,
        amount_usd: float,
        patient_name: str,
        reference_id: str,
    ) -> tuple[str, str]:
        if not (settings.paypal_client_id.strip() and settings.paypal_client_secret.strip()):
            order_id = f"pp_{uuid4().hex[:10]}"
            return order_id, f"https://www.sandbox.paypal.com/checkoutnow?token={order_id}"

        token = await self._get_paypal_token()
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{self.paypal_base}/v2/checkout/orders",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "intent": "CAPTURE",
                    "purchase_units": [
                        {
                            "reference_id": reference_id,
                            "description": f"Sreerudra Tele-Consultation - {patient_name}",
                            "amount": {"currency_code": "USD", "value": f"{amount_usd:.2f}"},
                        }
                    ],
                },
            )
            res.raise_for_status()
            data = res.json()
            order_id = str(data["id"])
            approve_url = next(
                (str(lk["href"]) for lk in (data.get("links") or []) if lk.get("rel") == "approve"),
                f"https://www.sandbox.paypal.com/checkoutnow?token={order_id}",
            )
            return order_id, approve_url

    async def verify_paypal_webhook(self, headers: dict[str, str], event_body: dict[str, Any]) -> bool:
        if not (settings.paypal_client_id.strip() and settings.paypal_client_secret.strip() and settings.paypal_webhook_id.strip()):
            return False
        token = await self._get_paypal_token()
        payload = {
            "auth_algo": headers.get("paypal-auth-algo", ""),
            "cert_url": headers.get("paypal-cert-url", ""),
            "transmission_id": headers.get("paypal-transmission-id", ""),
            "transmission_sig": headers.get("paypal-transmission-sig", ""),
            "transmission_time": headers.get("paypal-transmission-time", ""),
            "webhook_id": settings.paypal_webhook_id.strip(),
            "webhook_event": event_body,
        }
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.post(
                f"{self.paypal_base}/v1/notifications/verify-webhook-signature",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=payload,
            )
            if res.status_code >= 400:
                return False
            return str(res.json().get("verification_status") or "").upper() == "SUCCESS"

    async def fetch_razorpay_order_payments(self, order_id: str) -> list[dict[str, Any]]:
        """Recover missed payment webhooks by fetching payments for an order directly from Razorpay."""
        if not (settings.razorpay_key_id.strip() and settings.razorpay_key_secret.strip() and order_id.strip()):
            return []
        async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
            res = await client.get(
                f"https://api.razorpay.com/v1/orders/{order_id.strip()}/payments",
                auth=(settings.razorpay_key_id.strip(), settings.razorpay_key_secret.strip()),
            )
            if res.status_code >= 400:
                return []
            return list(res.json().get("items") or [])
