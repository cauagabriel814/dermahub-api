"""Leads queue: full messaging funnel from scheduled to returned."""
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.procedure_type import ProcedureType
from app.models.scheduled_message import MessageStatus, ScheduledMessage
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/leads", tags=["leads"])


class LeadUpdate(BaseModel):
    lead_status: str


def _compute_lead_status(sm: ScheduledMessage) -> str:
    """Derive funnel column from scheduled message state.

    Funnel order: waiting -> sent -> responded -> scheduled -> returned
    Side branch: not_interested (negative response)
    """
    # Terminal states first (manual or auto)
    if sm.lead_status == "returned":
        return "returned"
    if sm.lead_status == "scheduled":
        return "scheduled"
    if sm.lead_status == "not_interested":
        return "not_interested"
    # Auto-classified by webhook based on patient response
    if sm.response == "positive":
        return "responded"
    if sm.response == "negative":
        return "not_interested"
    # No response yet
    if sm.status in (MessageStatus.sent, MessageStatus.delivered):
        return "sent"
    # pending or failed
    return "waiting"


@router.get("")
async def list_leads(
    status: str | None = Query(None),
    search: str | None = Query(None),
    procedure_type: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    clinic_id = current_user.clinic_id

    # Hide leads older than 30 days that are still in waiting/contacted
    stale_cutoff = datetime.now(timezone.utc) - timedelta(days=30)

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
            # Exclude cancelled messages
            ScheduledMessage.status != MessageStatus.cancelled,
        )
    )

    if search:
        q = q.where(Patient.full_name.ilike(f"%{search}%"))
    if procedure_type:
        q = q.where(ProcedureType.name == procedure_type)
    if date_from:
        q = q.where(func.date(ScheduledMessage.scheduled_for) >= date_from)
    if date_to:
        q = q.where(func.date(ScheduledMessage.scheduled_for) <= date_to)

    q = q.order_by(ScheduledMessage.scheduled_for.desc()).offset(skip).limit(limit)
    result = await session.execute(q)
    rows = result.all()

    # Build items with computed status
    items = []
    for row in rows:
        sm = row.ScheduledMessage
        computed_status = _compute_lead_status(sm)

        # Skip stale waiting/contacted leads older than 30 days
        if computed_status in ("waiting", "contacted"):
            ref_date = sm.sent_at or sm.scheduled_for
            if ref_date and ref_date < stale_cutoff:
                continue

        # Calculate days since contact for stale indicators
        days_since_contact = None
        if computed_status == "contacted" and sm.sent_at:
            days_since_contact = (datetime.now(timezone.utc) - sm.sent_at).days

        if status and computed_status != status:
            continue

        items.append({
            "id": str(sm.id),
            "patient_name": row.full_name,
            "patient_phone": row.phone,
            "patient_id": str(sm.patient_id),
            "procedure_name": row.procedure_name,
            "procedure_price": row.procedure_price or 0,
            "scheduled_for": sm.scheduled_for.isoformat() if sm.scheduled_for else None,
            "sent_at": sm.sent_at.isoformat() if sm.sent_at else None,
            "responded_at": sm.responded_at.isoformat() if sm.responded_at else None,
            "lead_status": computed_status,
            "lead_contacted_at": sm.lead_contacted_at.isoformat() if sm.lead_contacted_at else None,
            "days_since_contact": days_since_contact,
        })

    # Summary counts
    summary = {"waiting": 0, "sent": 0, "responded": 0, "scheduled": 0, "returned": 0, "not_interested": 0}
    for item in items:
        s = item["lead_status"]
        if s in summary:
            summary[s] += 1

    return {
        "summary": summary,
        "items": items,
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
