import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord

from .schemas import ProcedureRecordCreate


async def list_procedure_records(
    session: AsyncSession,
    clinic_id: uuid.UUID,
    patient_id: uuid.UUID | None,
    skip: int,
    limit: int,
) -> list[ProcedureRecord]:
    q = select(ProcedureRecord).where(ProcedureRecord.clinic_id == clinic_id)
    if patient_id:
        q = q.where(ProcedureRecord.patient_id == patient_id)
    result = await session.execute(
        q.order_by(ProcedureRecord.procedure_date.desc()).offset(skip).limit(limit)
    )
    return list(result.scalars().all())


async def create_procedure_record(
    session: AsyncSession,
    clinic_id: uuid.UUID,
    user_id: uuid.UUID,
    data: ProcedureRecordCreate,
) -> ProcedureRecord:
    record = ProcedureRecord(
        clinic_id=clinic_id,
        created_by_user_id=user_id,
        **data.model_dump(),
    )
    session.add(record)
    # update patient last_procedure_date
    patient_result = await session.execute(
        select(Patient).where(Patient.id == data.patient_id)
    )
    patient = patient_result.scalar_one_or_none()
    if patient:
        patient.last_procedure_date = data.procedure_date
    await session.commit()
    await session.refresh(record)
    return record


async def get_procedure_record(
    session: AsyncSession, clinic_id: uuid.UUID, record_id: uuid.UUID
) -> ProcedureRecord | None:
    result = await session.execute(
        select(ProcedureRecord).where(
            ProcedureRecord.clinic_id == clinic_id, ProcedureRecord.id == record_id
        )
    )
    return result.scalar_one_or_none()
