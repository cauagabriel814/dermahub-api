"""Messaging module: WhatsApp webhook + message log listing."""
import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.integrations.whatsapp.uazapi import UazAPIProvider
from app.models.message_log import MessageLog
from app.models.scheduled_message import MessageStatus, ScheduledMessage
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(tags=["messaging"])

_provider = UazAPIProvider()


# ---- Webhook (public, no auth — UazAPI calls this) ----

@router.post("/webhooks/whatsapp", status_code=200)
async def whatsapp_webhook(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
):
    payload = await request.json()
    event = await _provider.handle_webhook(payload)

    # Update delivery status on matching scheduled message log
    if event.message_id:
        result = await session.execute(
            select(MessageLog).where(
                MessageLog.provider_message_id == event.message_id
            )
        )
        log = result.scalar_one_or_none()
        if log:
            status_map = {
                "DELIVERY_ACK": "delivered",
                "READ": "read",
                "PLAYED": "read",
            }
            new_status = status_map.get(event.event_type, event.event_type.lower())
            log.delivery_status = new_status

            # Mirror to ScheduledMessage
            if log.scheduled_message_id and new_status == "delivered":
                sm_result = await session.execute(
                    select(ScheduledMessage).where(
                        ScheduledMessage.id == log.scheduled_message_id
                    )
                )
                sm = sm_result.scalar_one_or_none()
                if sm:
                    sm.status = MessageStatus.delivered

            await session.commit()

    return {"ok": True}


# ---- Message log listing (authenticated) ----

@router.get("/messages", tags=["messages"])
async def list_message_logs(
    patient_id: uuid.UUID | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    q = select(MessageLog).where(MessageLog.clinic_id == current_user.clinic_id)
    if patient_id:
        q = q.where(MessageLog.patient_id == patient_id)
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
            "direction": log.direction,
            "content": log.content,
            "provider_message_id": log.provider_message_id,
            "sent_at": log.sent_at.isoformat() if log.sent_at else None,
            "delivery_status": log.delivery_status,
        }
        for log in logs
    ]
