"""CRUD for notification_recipients (clinic notification phones)."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.notification_recipient import DEFAULT_TEMPLATE, NotificationRecipient
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

from .schemas import (
    DefaultTemplateResponse,
    NotificationRecipientCreate,
    NotificationRecipientResponse,
    NotificationRecipientUpdate,
)

router = APIRouter(prefix="/notification-recipients", tags=["notification-recipients"])


@router.get("/default-template", response_model=DefaultTemplateResponse)
async def get_default_template(
    _user: User = Depends(get_current_user),
):
    return DefaultTemplateResponse(template=DEFAULT_TEMPLATE)


@router.get("", response_model=list[NotificationRecipientResponse])
async def list_recipients(
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        select(NotificationRecipient)
        .where(NotificationRecipient.clinic_id == current_user.clinic_id)
        .order_by(NotificationRecipient.name)
    )
    return list(result.scalars().all())


@router.post("", response_model=NotificationRecipientResponse, status_code=status.HTTP_201_CREATED)
async def create_recipient(
    body: NotificationRecipientCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    recipient = NotificationRecipient(
        clinic_id=current_user.clinic_id,
        name=body.name,
        phone=body.phone,
        message_template=body.message_template or DEFAULT_TEMPLATE,
        active=body.active,
    )
    session.add(recipient)
    await session.commit()
    await session.refresh(recipient)
    return recipient


@router.patch("/{recipient_id}", response_model=NotificationRecipientResponse)
async def update_recipient(
    recipient_id: uuid.UUID,
    body: NotificationRecipientUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        select(NotificationRecipient).where(
            NotificationRecipient.clinic_id == current_user.clinic_id,
            NotificationRecipient.id == recipient_id,
        )
    )
    recipient = result.scalar_one_or_none()
    if not recipient:
        raise HTTPException(status_code=404, detail="Recipient not found")

    for k, v in body.model_dump(exclude_none=True).items():
        setattr(recipient, k, v)

    await session.commit()
    await session.refresh(recipient)
    return recipient


@router.delete("/{recipient_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recipient(
    recipient_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        select(NotificationRecipient).where(
            NotificationRecipient.clinic_id == current_user.clinic_id,
            NotificationRecipient.id == recipient_id,
        )
    )
    recipient = result.scalar_one_or_none()
    if not recipient:
        raise HTTPException(status_code=404, detail="Recipient not found")

    await session.delete(recipient)
    await session.commit()
