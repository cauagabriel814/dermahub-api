import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.scheduled_message import MessageStatus
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

from . import service
from .schemas import ScheduledMessageResponse, ScheduledMessageUpdate

router = APIRouter(prefix="/scheduled-messages", tags=["scheduled-messages"])


@router.get("", response_model=list[ScheduledMessageResponse])
async def list_scheduled_messages(
    patient_id: uuid.UUID | None = Query(None),
    status: MessageStatus | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.list_scheduled_messages(
        session, current_user.clinic_id, patient_id, status, skip, limit
    )


@router.get("/{message_id}", response_model=ScheduledMessageResponse)
async def get_scheduled_message(
    message_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    msg = await service.get_scheduled_message(session, current_user.clinic_id, message_id)
    if not msg:
        raise HTTPException(status_code=404, detail="Scheduled message not found")
    return msg


@router.patch("/{message_id}", response_model=ScheduledMessageResponse)
async def update_scheduled_message(
    message_id: uuid.UUID,
    body: ScheduledMessageUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    msg = await service.get_scheduled_message(session, current_user.clinic_id, message_id)
    if not msg:
        raise HTTPException(status_code=404, detail="Scheduled message not found")
    return await service.update_scheduled_message(session, msg, body)
