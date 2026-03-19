import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.procedure_type import ProcedureType

from .schemas import ProcedureTypeCreate, ProcedureTypeUpdate


async def list_procedure_types(
    session: AsyncSession, clinic_id: uuid.UUID, active_only: bool = False
) -> list[ProcedureType]:
    q = select(ProcedureType).where(ProcedureType.clinic_id == clinic_id)
    if active_only:
        q = q.where(ProcedureType.active == True)  # noqa: E712
    result = await session.execute(q.order_by(ProcedureType.name))
    return list(result.scalars().all())


async def get_procedure_type(
    session: AsyncSession, clinic_id: uuid.UUID, type_id: uuid.UUID
) -> ProcedureType | None:
    result = await session.execute(
        select(ProcedureType).where(
            ProcedureType.clinic_id == clinic_id, ProcedureType.id == type_id
        )
    )
    return result.scalar_one_or_none()


async def create_procedure_type(
    session: AsyncSession, clinic_id: uuid.UUID, data: ProcedureTypeCreate
) -> ProcedureType:
    pt = ProcedureType(clinic_id=clinic_id, **data.model_dump())
    session.add(pt)
    await session.commit()
    await session.refresh(pt)
    return pt


async def update_procedure_type(
    session: AsyncSession, pt: ProcedureType, data: ProcedureTypeUpdate
) -> ProcedureType:
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(pt, k, v)
    await session.commit()
    await session.refresh(pt)
    return pt
