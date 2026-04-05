"""Messaging module: WhatsApp webhook + message log listing."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.message_log import MessageDirection, MessageLog
from app.models.patient import Patient
from app.models.scheduled_message import MessageStatus, ScheduledMessage
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(tags=["messaging"])


# ---- Response classification ----

POSITIVE_RESPONSES = {"sim", "yes", "quero", "confirmar", "agendar"}
NEGATIVE_RESPONSES = {"nao", "não", "no", "depois", "cancelar"}


def _classify_response(content: str, button_id: str = "") -> str | None:
    text = (button_id or content).strip().lower()
    if any(p in text for p in POSITIVE_RESPONSES):
        return "positive"
    if any(n in text for n in NEGATIVE_RESPONSES):
        return "negative"
    return None


# ---- Webhook (public, no auth — UazAPI calls this) ----

@router.post("/webhooks/whatsapp", status_code=200)
async def whatsapp_webhook(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
):
    import logging
    logger = logging.getLogger("dermahub.webhook")

    payload = await request.json()
    logger.warning(f"WEBHOOK PAYLOAD: {payload}")

    # Extract common fields
    msg_id = _extract_msg_id(payload)
    event_type = payload.get("event", "")
    from_me = payload.get("fromMe", False)
    logger.warning(f"WEBHOOK PARSED: event={event_type} fromMe={from_me} msg_id={msg_id}")

    # ── Delivery status updates (outbound) ──────────────────
    if event_type in ("DELIVERY_ACK", "READ", "PLAYED") and msg_id:
        result = await session.execute(
            select(MessageLog).where(MessageLog.provider_message_id == msg_id)
        )
        log = result.scalar_one_or_none()
        if log:
            status_map = {
                "DELIVERY_ACK": "delivered",
                "READ": "read",
                "PLAYED": "read",
            }
            log.delivery_status = status_map.get(event_type, event_type.lower())

            # Mirror to ScheduledMessage
            if log.scheduled_message_id:
                sm_result = await session.execute(
                    select(ScheduledMessage).where(ScheduledMessage.id == log.scheduled_message_id)
                )
                sm = sm_result.scalar_one_or_none()
                if sm and log.delivery_status == "delivered":
                    sm.status = MessageStatus.delivered

            await session.commit()

    # ── Inbound messages (patient replies, button clicks) ───
    elif not from_me and not event_type:
        chat_id = payload.get("chatid", "")
        content = _extract_content(payload)
        phone = chat_id.replace("@s.whatsapp.net", "").replace("@g.us", "")

        if phone and content:
            # Find patient by phone
            result = await session.execute(
                select(Patient).where(Patient.phone.contains(phone[-11:]))
            )
            patient = result.scalar_one_or_none()

            if patient:
                # Check if it's a button reply
                selected_id = payload.get("content", {}).get("selectedButtonId", "")
                button_text = payload.get("content", {}).get("selectedButtonText", "")

                log_content = content
                if selected_id:
                    log_content = f"[Botao: {button_text or selected_id}] {content}"

                log = MessageLog(
                    clinic_id=patient.clinic_id,
                    patient_id=patient.id,
                    direction=MessageDirection.inbound,
                    content=log_content,
                    provider_message_id=msg_id or "",
                    sent_at=datetime.now(timezone.utc),
                    delivery_status="received",
                )
                session.add(log)

                # Classify and link to ScheduledMessage
                classification = _classify_response(content, selected_id)
                if classification:
                    sm_result = await session.execute(
                        select(ScheduledMessage)
                        .where(
                            ScheduledMessage.patient_id == patient.id,
                            ScheduledMessage.status.in_([MessageStatus.sent, MessageStatus.delivered]),
                            ScheduledMessage.response.is_(None),
                        )
                        .order_by(ScheduledMessage.sent_at.desc())
                        .limit(1)
                    )
                    sm = sm_result.scalar_one_or_none()
                    if sm:
                        sm.response = classification
                        sm.responded_at = datetime.now(timezone.utc)
                        if classification == "positive":
                            sm.lead_status = "waiting"

                await session.commit()

    return {"ok": True}


def _extract_msg_id(payload: dict) -> str:
    """Extract message ID from various UazAPI webhook formats."""
    key = payload.get("key", {})
    if isinstance(key, dict):
        return key.get("id", "") or ""
    return payload.get("id", "") or ""


def _extract_content(payload: dict) -> str:
    """Extract text content from inbound message."""
    content = payload.get("content", {})
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        # Regular text
        text = content.get("text", "")
        if text:
            return text
        # Button reply
        selected = content.get("selectedButtonText", "") or content.get("selectedButtonId", "")
        if selected:
            return selected
        # List reply
        title = content.get("singleSelectReply", {}).get("selectedRowId", "")
        if title:
            return title
        # Extended text
        ext = content.get("extendedTextMessage", {})
        if ext:
            return ext.get("text", "")
    return ""


# ---- Message log listing (authenticated) ----

@router.get("/messages", tags=["messages"])
async def list_message_logs(
    patient_id: uuid.UUID | None = Query(None),
    direction: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    q = select(MessageLog).where(MessageLog.clinic_id == current_user.clinic_id)
    if patient_id:
        q = q.where(MessageLog.patient_id == patient_id)
    if direction:
        q = q.where(MessageLog.direction == direction)
    result = await session.execute(
        q.order_by(MessageLog.sent_at.desc()).offset(skip).limit(limit)
    )
    logs = list(result.scalars().all())
    return [
        {
            "id": str(log.id),
            "clinic_id": str(log.clinic_id),
            "patient_id": str(log.patient_id),
            "scheduled_message_id": str(log.scheduled_message_id) if log.scheduled_message_id else None,
            "direction": log.direction.value if hasattr(log.direction, 'value') else log.direction,
            "content": log.content,
            "provider_message_id": log.provider_message_id,
            "sent_at": log.sent_at.isoformat() if log.sent_at else None,
            "delivery_status": log.delivery_status,
        }
        for log in logs
    ]
