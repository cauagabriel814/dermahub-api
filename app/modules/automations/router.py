import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.automation_rule import AutomationRule
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

from . import service
from .schemas import AutomationRuleCreate, AutomationRuleResponse, AutomationRuleUpdate

router = APIRouter(prefix="/automations", tags=["automations"])


@router.get("", response_model=list[AutomationRuleResponse])
async def list_rules(
    procedure_type_id: uuid.UUID | None = Query(None),
    active_only: bool = Query(False),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.list_rules(
        session, current_user.clinic_id, procedure_type_id, active_only
    )


@router.post("", response_model=AutomationRuleResponse, status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: AutomationRuleCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.create_rule(session, current_user.clinic_id, body)


@router.get("/{rule_id}", response_model=AutomationRuleResponse)
async def get_rule(
    rule_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    rule = await service.get_rule(session, current_user.clinic_id, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Automation rule not found")
    return rule


@router.patch("/{rule_id}", response_model=AutomationRuleResponse)
async def update_rule(
    rule_id: uuid.UUID,
    body: AutomationRuleUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    rule = await service.get_rule(session, current_user.clinic_id, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Automation rule not found")
    return await service.update_rule(session, rule, body)


@router.delete("/{rule_id}", status_code=204)
async def delete_automation_rule(
    rule_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        select(AutomationRule).where(
            AutomationRule.clinic_id == current_user.clinic_id,
            AutomationRule.id == rule_id,
        )
    )
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(status_code=404, detail="Automation rule not found")
    # Unlink message logs and delete scheduled messages to avoid FK constraints
    from sqlalchemy import delete as sql_delete, update as sql_update
    from app.models.scheduled_message import ScheduledMessage
    from app.models.message_log import MessageLog

    sm_ids_result = await session.execute(
        select(ScheduledMessage.id).where(ScheduledMessage.automation_rule_id == rule_id)
    )
    sm_ids = [row[0] for row in sm_ids_result.all()]

    if sm_ids:
        await session.execute(
            sql_update(MessageLog)
            .where(MessageLog.scheduled_message_id.in_(sm_ids))
            .values(scheduled_message_id=None)
        )
        await session.execute(
            sql_delete(ScheduledMessage).where(ScheduledMessage.automation_rule_id == rule_id)
        )

    await session.delete(rule)
    await session.commit()
