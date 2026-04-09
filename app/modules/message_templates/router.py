import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

from . import service
from .schemas import MessageTemplateCreate, MessageTemplateResponse, MessageTemplateUpdate

router = APIRouter(prefix="/message-templates", tags=["message-templates"])


@router.get("", response_model=list[MessageTemplateResponse])
async def list_templates(
    active_only: bool = Query(False),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.list_templates(session, current_user.clinic_id, active_only)


@router.post("", response_model=MessageTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template(
    body: MessageTemplateCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.create_template(session, current_user.clinic_id, body)


@router.get("/{template_id}", response_model=MessageTemplateResponse)
async def get_template(
    template_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    template = await service.get_template(session, current_user.clinic_id, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Message template not found")
    return template


@router.patch("/{template_id}", response_model=MessageTemplateResponse)
async def update_template(
    template_id: uuid.UUID,
    body: MessageTemplateUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    template = await service.get_template(session, current_user.clinic_id, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Message template not found")
    return await service.update_template(session, template, body)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    template = await service.get_template(session, current_user.clinic_id, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Message template not found")
    await service.delete_template(session, template)
