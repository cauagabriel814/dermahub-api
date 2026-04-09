import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.message_template import MessageTemplate

from .schemas import MessageTemplateCreate, MessageTemplateUpdate


async def list_templates(
    session: AsyncSession, clinic_id: uuid.UUID, active_only: bool = False
) -> list[MessageTemplate]:
    q = select(MessageTemplate).where(MessageTemplate.clinic_id == clinic_id)
    if active_only:
        q = q.where(MessageTemplate.active == True)  # noqa: E712
    result = await session.execute(q.order_by(MessageTemplate.name))
    return list(result.scalars().all())


async def get_template(
    session: AsyncSession, clinic_id: uuid.UUID, template_id: uuid.UUID
) -> MessageTemplate | None:
    result = await session.execute(
        select(MessageTemplate).where(
            MessageTemplate.clinic_id == clinic_id,
            MessageTemplate.id == template_id,
        )
    )
    return result.scalar_one_or_none()


async def create_template(
    session: AsyncSession, clinic_id: uuid.UUID, data: MessageTemplateCreate
) -> MessageTemplate:
    template = MessageTemplate(clinic_id=clinic_id, **data.model_dump())
    session.add(template)
    await session.commit()
    await session.refresh(template)
    return template


async def update_template(
    session: AsyncSession, template: MessageTemplate, data: MessageTemplateUpdate
) -> MessageTemplate:
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(template, k, v)
    await session.commit()
    await session.refresh(template)
    return template


async def delete_template(session: AsyncSession, template: MessageTemplate) -> None:
    await session.delete(template)
    await session.commit()
