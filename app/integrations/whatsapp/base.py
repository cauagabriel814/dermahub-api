from dataclasses import dataclass
from typing import Protocol


@dataclass
class MessageResult:
    success: bool
    provider_message_id: str
    error: str | None = None


@dataclass
class DeliveryStatus:
    message_id: str
    status: str


@dataclass
class WebhookEvent:
    event_type: str
    message_id: str
    data: dict


class WhatsAppProvider(Protocol):
    async def send_message(self, to: str, content: str) -> MessageResult: ...
    async def get_status(self, message_id: str) -> DeliveryStatus: ...
    async def handle_webhook(self, payload: dict) -> WebhookEvent: ...
