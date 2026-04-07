import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

from . import service
from .schemas import ProcedureTypeCreate, ProcedureTypeResponse, ProcedureTypeUpdate

router = APIRouter(prefix="/procedure-types", tags=["procedure-types"])


@router.get("", response_model=list[ProcedureTypeResponse])
async def list_procedure_types(
    active_only: bool = Query(False),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.list_procedure_types(session, current_user.clinic_id, active_only)


@router.post("", response_model=ProcedureTypeResponse, status_code=status.HTTP_201_CREATED)
async def create_procedure_type(
    body: ProcedureTypeCreate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    return await service.create_procedure_type(session, current_user.clinic_id, body)


@router.get("/{type_id}", response_model=ProcedureTypeResponse)
async def get_procedure_type(
    type_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    pt = await service.get_procedure_type(session, current_user.clinic_id, type_id)
    if not pt:
        raise HTTPException(status_code=404, detail="Procedure type not found")
    return pt


@router.patch("/{type_id}", response_model=ProcedureTypeResponse)
async def update_procedure_type(
    type_id: uuid.UUID,
    body: ProcedureTypeUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    pt = await service.get_procedure_type(session, current_user.clinic_id, type_id)
    if not pt:
        raise HTTPException(status_code=404, detail="Procedure type not found")
    return await service.update_procedure_type(session, pt, body)


@router.delete("/{procedure_type_id}", status_code=204)
async def delete_procedure_type(
    procedure_type_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    from app.models.procedure_type import ProcedureType
    result = await session.execute(
        select(ProcedureType).where(
            ProcedureType.clinic_id == current_user.clinic_id,
            ProcedureType.id == procedure_type_id,
        )
    )
    pt = result.scalar_one_or_none()
    if not pt:
        raise HTTPException(status_code=404, detail="Procedure type not found")
    await session.delete(pt)
    await session.commit()
