import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

from . import service
from .schemas import ProcedureRecordCreate, ProcedureRecordResponse, ProcedureRecordUpdate

router = APIRouter(prefix="/procedure-records", tags=["procedure-records"])


@router.get("", response_model=list[ProcedureRecordResponse])
async def list_procedure_records(
    patient_id: uuid.UUID | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.list_procedure_records(
        session, current_user.clinic_id, patient_id, skip, limit
    )


@router.post("", response_model=ProcedureRecordResponse, status_code=status.HTTP_201_CREATED)
async def create_procedure_record(
    body: ProcedureRecordCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.create_procedure_record(
        session, current_user.clinic_id, current_user.id, body
    )


@router.get("/{record_id}", response_model=ProcedureRecordResponse)
async def get_procedure_record(
    record_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    record = await service.get_procedure_record(session, current_user.clinic_id, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    return record


@router.patch("/{record_id}", response_model=ProcedureRecordResponse)
async def update_procedure_record(
    record_id: uuid.UUID,
    body: ProcedureRecordUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    record = await service.get_procedure_record(session, current_user.clinic_id, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    return await service.update_procedure_record(session, record, body)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_procedure_record(
    record_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    record = await service.get_procedure_record(session, current_user.clinic_id, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    await service.delete_procedure_record(session, record)
