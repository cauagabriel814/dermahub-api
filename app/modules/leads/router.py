"""Leads queue: patients who responded positively to recall messages."""
import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.procedure_type import ProcedureType
from app.models.scheduled_message import ScheduledMessage
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/leads", tags=["leads"])


class LeadUpdate(BaseModel):
    lead_status: str


@router.get("")
async def list_leads(
    status: str | None = Query(None),
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    clinic_id = current_user.clinic_id

    q = (
        select(
            ScheduledMessage,
            Patient.full_name,
            Patient.phone,
            ProcedureType.name.label("procedure_name"),
            ProcedureType.price.label("procedure_price"),
        )
        .join(Patient, ScheduledMessage.patient_id == Patient.id)
        .join(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .join(ProcedureType, ProcedureRecord.procedure_type_id == ProcedureType.id)
        .where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.response == "positive",
            ScheduledMessage.lead_status.isnot(None),
        )
    )

    if status:
        q = q.where(ScheduledMessage.lead_status == status)
    if search:
        q = q.where(Patient.full_name.ilike(f"%{search}%"))

    q = q.order_by(ScheduledMessage.responded_at.desc()).offset(skip).limit(limit)
    result = await session.execute(q)
    rows = result.all()

    # Summary counts
    waiting = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.response == "positive",
            ScheduledMessage.lead_status == "waiting",
        )
    ) or 0
    contacted_today = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.lead_status == "contacted",
            func.date(ScheduledMessage.lead_contacted_at) == date.today(),
        )
    ) or 0
    scheduled = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.response == "positive",
            ScheduledMessage.lead_status == "scheduled",
        )
    ) or 0

    return {
        "summary": {
            "waiting": waiting,
            "contacted_today": contacted_today,
            "scheduled": scheduled,
        },
        "items": [
            {
                "id": str(row.ScheduledMessage.id),
                "patient_name": row.full_name,
                "patient_phone": row.phone,
                "patient_id": str(row.ScheduledMessage.patient_id),
                "procedure_name": row.procedure_name,
                "procedure_price": row.procedure_price or 0,
                "responded_at": row.ScheduledMessage.responded_at.isoformat() if row.ScheduledMessage.responded_at else None,
                "lead_status": row.ScheduledMessage.lead_status,
                "lead_contacted_at": row.ScheduledMessage.lead_contacted_at.isoformat() if row.ScheduledMessage.lead_contacted_at else None,
            }
            for row in rows
        ],
    }


@router.patch("/{lead_id}")
async def update_lead(
    lead_id: uuid.UUID,
    body: LeadUpdate,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    result = await session.execute(
        select(ScheduledMessage).where(
            ScheduledMessage.clinic_id == current_user.clinic_id,
            ScheduledMessage.id == lead_id,
        )
    )
    sm = result.scalar_one_or_none()
    if not sm:
        raise HTTPException(status_code=404, detail="Lead not found")

    sm.lead_status = body.lead_status
    if body.lead_status == "contacted":
        sm.lead_contacted_at = datetime.now(timezone.utc)

    await session.commit()
    await session.refresh(sm)
    return {"ok": True, "lead_status": sm.lead_status}
