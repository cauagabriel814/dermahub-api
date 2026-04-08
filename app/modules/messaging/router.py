"""Messaging module: WhatsApp webhook + message log listing."""
import logging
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
logger = logging.getLogger("dermahub.webhook")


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
    payload = await request.json()

    # UazAPI wraps message data inside payload["message"]
    message = payload.get("message", {})
    event_type = payload.get("EventType", "") or payload.get("event", "")
    from_me = message.get("fromMe", payload.get("fromMe", False))
    msg_id = message.get("messageid", "") or message.get("id", "") or _extract_msg_id(payload)
    chat_id = message.get("chatid", payload.get("chatid", ""))

    logger.info(f"Webhook: event={event_type} fromMe={from_me} msg_id={msg_id} chatid={chat_id}")

    # ── Delivery status updates ─────────────────────────────
    if event_type in ("DELIVERY_ACK", "READ", "PLAYED", "message-status") and msg_id:
        result = await session.execute(
            select(MessageLog).where(MessageLog.provider_message_id.contains(msg_id))
        )
        log = result.scalar_one_or_none()
        if log:
            status_map = {
                "DELIVERY_ACK": "delivered",
                "READ": "read",
                "PLAYED": "read",
            }
            log.delivery_status = status_map.get(event_type, event_type.lower())

            if log.scheduled_message_id and log.delivery_status == "delivered":
                sm_result = await session.execute(
                    select(ScheduledMessage).where(ScheduledMessage.id == log.scheduled_message_id)
                )
                sm = sm_result.scalar_one_or_none()
                if sm:
                    sm.status = MessageStatus.delivered

            await session.commit()

    # ── Inbound messages (patient replies, button clicks) ───
    elif event_type == "messages" and not from_me:
        phone = chat_id.replace("@s.whatsapp.net", "").replace("@g.us", "")

        # Extract content from UazAPI message format
        msg_content = message.get("content", {})
        vote = message.get("vote", "")
        text = message.get("text", "")
        button_id = message.get("buttonOrListid", "")

        # For button replies: selectedID / selectedDisplayText
        selected_id = ""
        selected_text = ""
        if isinstance(msg_content, dict):
            selected_id = msg_content.get("selectedID", "") or msg_content.get("selectedButtonId", "")
            selected_text = msg_content.get("selectedDisplayText", "") or msg_content.get("selectedButtonText", "")

        # Best content: vote > selectedText > selectedID > buttonId > text
        content = vote or selected_text or selected_id or button_id or text
        # Best button id for classification
        btn_id = selected_id or button_id or vote

        logger.info(f"Inbound: phone={phone} content={content} btn_id={btn_id} vote={vote}")

        if phone and content:
            # Find patient by phone — normalize and try multiple strategies
            # UazAPI sometimes drops the 9th digit (5541XXXXXXXX vs 55419XXXXXXXX)
            phone_digits = phone.lstrip("55") if phone.startswith("55") else phone
            # Try exact contains first, then last 8 digits as fallback
            result = await session.execute(
                select(Patient).where(Patient.phone.contains(phone_digits[-8:]))
            )
            patient = result.scalar_one_or_none()

            if patient:
                log_content = content
                if btn_id:
                    log_content = f"[Botao: {selected_text or btn_id}] {content}"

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
                classification = _classify_response(content, btn_id)
                logger.info(f"Classification: {classification} for patient {patient.full_name}")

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
                        logger.info(f"ScheduledMessage {sm.id} -> response={classification} lead={sm.lead_status}")

                await session.commit()
            else:
                logger.warning(f"Patient not found for phone: {phone}")

    return {"ok": True}


def _extract_msg_id(payload: dict) -> str:
    key = payload.get("key", {})
    if isinstance(key, dict):
        return key.get("id", "") or ""
    return payload.get("id", "") or ""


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
    from app.models.procedure_record import ProcedureRecord
    from app.models.procedure_type import ProcedureType

    q = (
        select(
            MessageLog,
            Patient.full_name.label("patient_name"),
            ProcedureType.name.label("procedure_name"),
        )
        .join(Patient, MessageLog.patient_id == Patient.id)
        .outerjoin(ScheduledMessage, MessageLog.scheduled_message_id == ScheduledMessage.id)
        .outerjoin(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .outerjoin(ProcedureType, ProcedureRecord.procedure_type_id == ProcedureType.id)
        .where(MessageLog.clinic_id == current_user.clinic_id)
    )
    if patient_id:
        q = q.where(MessageLog.patient_id == patient_id)
    if direction:
        q = q.where(MessageLog.direction == direction)
    result = await session.execute(
        q.order_by(MessageLog.sent_at.desc()).offset(skip).limit(limit)
    )
    rows = result.all()
    return [
        {
            "id": str(row[0].id),
            "clinic_id": str(row[0].clinic_id),
            "patient_id": str(row[0].patient_id),
            "patient_name": row.patient_name,
            "procedure_name": row.procedure_name,
            "scheduled_message_id": str(row[0].scheduled_message_id) if row[0].scheduled_message_id else None,
            "direction": row[0].direction.value if hasattr(row[0].direction, 'value') else row[0].direction,
            "content": row[0].content,
            "provider_message_id": row[0].provider_message_id,
            "sent_at": row[0].sent_at.isoformat() if row[0].sent_at else None,
            "delivery_status": row[0].delivery_status,
        }
        for row in rows
    ]
