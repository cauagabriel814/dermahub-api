import httpx

from app.core.config import settings

from .base import DeliveryStatus, MessageResult, WebhookEvent


class UazAPIProvider:
    def __init__(self) -> None:
        self.base_url = settings.UAZAPI_BASE_URL.rstrip("/")
        self.token = settings.UAZAPI_TOKEN
        self.instance = settings.UAZAPI_INSTANCE

    def _headers(self) -> dict:
        return {"token": self.token, "Content-Type": "application/json"}

    async def send_message(self, to: str, content: str) -> MessageResult:
        # Normalize phone: strip non-digits, ensure country code
        phone = "".join(c for c in to if c.isdigit())
        if not phone.startswith("55"):
            phone = "55" + phone

        url = f"{self.base_url}/message/text/{self.instance}"
        payload = {"number": phone, "text": content}

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(url, json=payload, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                msg_id = data.get("key", {}).get("id", "") or data.get("id", "")
                return MessageResult(success=True, provider_message_id=str(msg_id))
        except httpx.HTTPStatusError as exc:
            return MessageResult(
                success=False,
                provider_message_id="",
                error=f"HTTP {exc.response.status_code}: {exc.response.text}",
            )
        except Exception as exc:
            return MessageResult(success=False, provider_message_id="", error=str(exc))

    async def get_status(self, message_id: str) -> DeliveryStatus:
        # UazAPI does not expose a direct status endpoint; rely on webhooks
        return DeliveryStatus(message_id=message_id, status="unknown")

    async def handle_webhook(self, payload: dict) -> WebhookEvent:
        event_type = payload.get("event", "unknown")
        msg_id = (
            payload.get("key", {}).get("id", "")
            or payload.get("id", "")
        )
        return WebhookEvent(event_type=event_type, message_id=str(msg_id), data=payload)
