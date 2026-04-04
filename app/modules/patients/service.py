import uuid

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patient import Patient

from .schemas import PatientCreate, PatientUpdate


async def list_patients(
    session: AsyncSession,
    clinic_id: uuid.UUID,
    search: str | None,
    skip: int,
    limit: int,
) -> tuple[list[Patient], int]:
    q = select(Patient).where(Patient.clinic_id == clinic_id)
    if search:
        pattern = f"%{search}%"
        q = q.where(or_(Patient.full_name.ilike(pattern), Patient.phone.ilike(pattern)))
    total_q = select(func.count()).select_from(q.subquery())
    total = (await session.execute(total_q)).scalar_one()
    items = (
        await session.execute(q.offset(skip).limit(limit).order_by(Patient.full_name))
    ).scalars().all()
    return list(items), total


async def get_patient(
    session: AsyncSession, clinic_id: uuid.UUID, patient_id: uuid.UUID
) -> Patient | None:
    result = await session.execute(
        select(Patient).where(Patient.clinic_id == clinic_id, Patient.id == patient_id)
    )
    return result.scalar_one_or_none()


async def create_patient(
    session: AsyncSession, clinic_id: uuid.UUID, data: PatientCreate
) -> Patient:
    # Check duplicate phone
    if data.phone:
        existing = await session.execute(
            select(Patient).where(Patient.clinic_id == clinic_id, Patient.phone == data.phone)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Ja existe um paciente com este telefone")

    patient = Patient(clinic_id=clinic_id, **data.model_dump())
    session.add(patient)
    await session.commit()
    await session.refresh(patient)
    return patient


async def update_patient(
    session: AsyncSession, patient: Patient, data: PatientUpdate
) -> Patient:
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(patient, k, v)
    await session.commit()
    await session.refresh(patient)
    return patient


async def delete_patient(session: AsyncSession, patient: Patient) -> None:
    await session.delete(patient)
    await session.commit()
