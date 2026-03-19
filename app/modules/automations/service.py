import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation_rule import AutomationRule

from .schemas import AutomationRuleCreate, AutomationRuleUpdate


async def list_rules(
    session: AsyncSession,
    clinic_id: uuid.UUID,
    procedure_type_id: uuid.UUID | None = None,
    active_only: bool = False,
) -> list[AutomationRule]:
    q = select(AutomationRule).where(AutomationRule.clinic_id == clinic_id)
    if procedure_type_id:
        q = q.where(AutomationRule.procedure_type_id == procedure_type_id)
    if active_only:
        q = q.where(AutomationRule.active == True)  # noqa: E712
    result = await session.execute(
        q.order_by(AutomationRule.procedure_type_id, AutomationRule.sort_order)
    )
    return list(result.scalars().all())


async def get_rule(
    session: AsyncSession, clinic_id: uuid.UUID, rule_id: uuid.UUID
) -> AutomationRule | None:
    result = await session.execute(
        select(AutomationRule).where(
            AutomationRule.clinic_id == clinic_id,
            AutomationRule.id == rule_id,
        )
    )
    return result.scalar_one_or_none()


async def create_rule(
    session: AsyncSession, clinic_id: uuid.UUID, data: AutomationRuleCreate
) -> AutomationRule:
    rule = AutomationRule(clinic_id=clinic_id, **data.model_dump())
    session.add(rule)
    await session.commit()
    await session.refresh(rule)
    return rule


async def update_rule(
    session: AsyncSession, rule: AutomationRule, data: AutomationRuleUpdate
) -> AutomationRule:
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(rule, k, v)
    await session.commit()
    await session.refresh(rule)
    return rule
