"""Dashboard summary stats and upcoming recalls."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.message_log import MessageLog
from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.scheduled_message import MessageStatus, ScheduledMessage
from app.models.user import User
from app.modules.auth.dependencies import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
async def dashboard_summary(
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    clinic_id = current_user.clinic_id

    # Total patients
    total_patients = await session.scalar(
        select(func.count(Patient.id)).where(Patient.clinic_id == clinic_id)
    )

    # Procedures this month
    today = date.today()
    month_start = today.replace(day=1)
    procedures_this_month = await session.scalar(
        select(func.count(ProcedureRecord.id)).where(
            ProcedureRecord.clinic_id == clinic_id,
            ProcedureRecord.procedure_date >= month_start,
        )
    )

    # Pending scheduled messages
    pending_messages = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status == MessageStatus.pending,
        )
    )

    # Messages sent this month
    messages_sent_month = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status == MessageStatus.sent,
            ScheduledMessage.sent_at >= month_start,  # type: ignore[arg-type]
        )
    )

    return {
        "total_patients": total_patients or 0,
        "procedures_this_month": procedures_this_month or 0,
        "pending_messages": pending_messages or 0,
        "messages_sent_this_month": messages_sent_month or 0,
    }


@router.get("/upcoming-recalls")
async def upcoming_recalls(
    days: int = 7,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_current_user),
):
    clinic_id = current_user.clinic_id
    today = date.today()
    until = today + timedelta(days=days)

    result = await session.execute(
        select(ScheduledMessage).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status == MessageStatus.pending,
            ScheduledMessage.scheduled_for >= today,  # type: ignore[arg-type]
            ScheduledMessage.scheduled_for <= until,  # type: ignore[arg-type]
        ).order_by(ScheduledMessage.scheduled_for)
    )
    messages = list(result.scalars().all())

    return [
        {
            "id": str(m.id),
            "patient_id": str(m.patient_id),
            "scheduled_for": m.scheduled_for.isoformat(),
            "content": m.content,
            "status": m.status,
        }
        for m in messages
    ]
