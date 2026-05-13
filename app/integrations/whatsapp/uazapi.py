"""
UazAPI WhatsApp provider.

Endpoints used:
  POST /send/text     — plain text messages
  POST /send/menu     — interactive: buttons, lists, polls, carousel
  POST /send/carousel — media carousel with images (alternate format)

/send/menu payload structure:
  {
    "number": "55...",
    "type": "button|list|poll|carousel",
    "text": "...",
    "choices": [...],
    "footerText": "...",       (optional)
    "listButton": "...",       (optional, for lists)
    "selectableCount": 1,      (optional, for polls)
    "imageButton": "https://..." (optional, for buttons with image)
  }

Button choices format:
  "Texto|id"                    — reply button
  "Texto|https://..."           — URL button
  "Texto|copy:codigo"           — copy button
  "Texto|call:+55..."           — call button

Carousel choices format:
  "[Titulo do card\\nDescricao]" — card header
  "{https://imagem.jpg}"         — card image
  "Texto|id"                     — card button
"""

import httpx

from app.core.config import settings

from .base import DeliveryStatus, MessageResult, WebhookEvent


class UazAPIProvider:
    def __init__(self) -> None:
        self.base_url = settings.UAZAPI_BASE_URL.rstrip("/")
        self.instance = settings.UAZAPI_INSTANCE

    def _headers(self) -> dict:
        return {"token": self.instance, "Content-Type": "application/json"}

    async def send_message(
        self,
        to: str,
        content: str,
        message_type: str = "text",
        components: dict | None = None,
    ) -> MessageResult:
        phone = "".join(c for c in to if c.isdigit())
        if not phone.startswith("55"):
            phone = "55" + phone

        try:
            if message_type == "text" or not components:
                return await self._send_text(phone, content)
            elif message_type == "buttons":
                return await self._send_menu_buttons(phone, content, components)
            elif message_type == "carousel":
                return await self._send_menu_carousel(phone, content, components)
            elif message_type == "list":
                return await self._send_menu_list(phone, content, components)
            elif message_type == "poll":
                return await self._send_menu_poll(phone, content, components)
            else:
                return await self._send_text(phone, content)
        except httpx.HTTPStatusError as exc:
            return MessageResult(
                success=False,
                provider_message_id="",
                error=f"HTTP {exc.response.status_code}: {exc.response.text}",
            )
        except Exception as exc:
            return MessageResult(success=False, provider_message_id="", error=str(exc))

    # ── Plain text ────────────────────────────────────────────
    async def _send_text(self, phone: str, text: str) -> MessageResult:
        url = f"{self.base_url}/send/text"
        payload = {"number": phone, "text": text}
        return await self._do_request(url, payload)

    # ── Buttons via /send/menu ────────────────────────────────
    async def _send_menu_buttons(self, phone: str, text: str, components: dict) -> MessageResult:
        """
        components:
          buttons: [{id, text, type}]
          footerText: str (optional)
          imageButton: str (optional)
        """
        choices = []
        for btn in components.get("buttons", []):
            btn_text = btn.get("text", "")
            btn_id = btn.get("id", btn_text)
            btn_type = btn.get("type", "REPLY").upper()

            if btn_type == "URL":
                choices.append(f"{btn_text}|{btn_id}")
            elif btn_type == "COPY":
                choices.append(f"{btn_text}|copy:{btn_id}")
            elif btn_type == "CALL":
                phone_id = btn_id if btn_id.startswith("+") else f"+{btn_id}"
                choices.append(f"{btn_text}|call:{phone_id}")
            else:  # REPLY
                choices.append(f"{btn_text}|{btn_id}")

        payload: dict = {
            "number": phone,
            "type": "button",
            "text": text,
            "choices": choices,
        }
        if components.get("footerText"):
            payload["footerText"] = components["footerText"]
        if components.get("imageButton"):
            payload["imageButton"] = components["imageButton"]

        return await self._do_request(f"{self.base_url}/send/menu", payload)

    # ── List via /send/menu ───────────────────────────────────
    async def _send_menu_list(self, phone: str, text: str, components: dict) -> MessageResult:
        """
        components:
          choices: ["[Secao]", "Item|id|descricao", ...]
          listButton: str
          footerText: str (optional)
        """
        payload: dict = {
            "number": phone,
            "type": "list",
            "text": text,
            "choices": components.get("choices", []),
        }
        if components.get("listButton"):
            payload["listButton"] = components["listButton"]
        if components.get("footerText"):
            payload["footerText"] = components["footerText"]
        if components.get("selectableCount"):
            payload["selectableCount"] = components["selectableCount"]

        return await self._do_request(f"{self.base_url}/send/menu", payload)

    # ── Poll via /send/menu ───────────────────────────────────
    async def _send_menu_poll(self, phone: str, text: str, components: dict) -> MessageResult:
        """
        components:
          choices: ["Opcao 1", "Opcao 2", ...]
          selectableCount: int (default 1)
        """
        payload: dict = {
            "number": phone,
            "type": "poll",
            "text": text,
            "choices": components.get("choices", []),
            "selectableCount": components.get("selectableCount", 1),
        }
        return await self._do_request(f"{self.base_url}/send/menu", payload)

    # ── Carousel via /send/menu ───────────────────────────────
    async def _send_menu_carousel(self, phone: str, text: str, components: dict) -> MessageResult:
        """
        components:
          carousel: [{text, image?, buttons: [{id, text, type}]}]

        Converts to UazAPI choices format:
          "[Titulo\\nDescricao]", "{imagem}", "Botao|id", ...
        """
        choices = []
        for card in components.get("carousel", []):
            # Card header
            card_text = card.get("text", "")
            choices.append(f"[{card_text}]")
            # Card image
            if card.get("image"):
                choices.append(f"{{{card['image']}}}")
            # Card buttons
            for btn in card.get("buttons", []):
                btn_text = btn.get("text", "")
                btn_id = btn.get("id", btn_text)
                btn_type = btn.get("type", "REPLY").upper()

                if btn_type == "URL":
                    choices.append(f"{btn_text}|{btn_id}")
                elif btn_type == "COPY":
                    choices.append(f"{btn_text}|copy:{btn_id}")
                elif btn_type == "CALL":
                    phone_id = btn_id if btn_id.startswith("+") else f"+{btn_id}"
                    choices.append(f"{btn_text}|call:{phone_id}")
                else:
                    choices.append(f"{btn_text}|{btn_id}")

        payload: dict = {
            "number": phone,
            "type": "carousel",
            "text": text,
            "choices": choices,
        }
        return await self._do_request(f"{self.base_url}/send/menu", payload)

    # ── HTTP request ──────────────────────────────────────────
    async def _do_request(self, url: str, payload: dict) -> MessageResult:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            msg_id = data.get("key", {}).get("id", "") or data.get("id", "")
            return MessageResult(success=True, provider_message_id=str(msg_id))

    async def get_status(self, message_id: str) -> DeliveryStatus:
        return DeliveryStatus(message_id=message_id, status="unknown")

    async def get_instance_status(self) -> dict:
        """Returns the WhatsApp instance connection state from UazAPI.

        UazAPI exposes /instance/status which typically returns:
          {"instance": {..., "status": "connected"|"disconnected"|"connecting", ...}}
        """
        url = f"{self.base_url}/instance/status"
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    async def get_qrcode(self) -> dict:
        """Triggers a new QR code on the UazAPI instance.

        UazAPI: POST /instance/connect returns { qrcode: "data:image/png;base64,...", ... }
        """
        url = f"{self.base_url}/instance/connect"
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=self._headers(), json={})
            resp.raise_for_status()
            return resp.json()

    async def handle_webhook(self, payload: dict) -> WebhookEvent:
        event_type = payload.get("event", "unknown")
        msg_id = (
            payload.get("key", {}).get("id", "")
            or payload.get("id", "")
        )
        return WebhookEvent(event_type=event_type, message_id=str(msg_id), data=payload)
