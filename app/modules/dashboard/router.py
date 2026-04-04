"""Dashboard summary stats and upcoming recalls."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models.message_log import MessageLog
from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.procedure_type import ProcedureType
from app.models.scheduled_message import MessageStatus, ScheduledMessage
from app.models.user import User
from app.modules.auth.dependencies import get_admin_user, get_current_user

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


@router.get("/roi")
async def roi_dashboard(
    period: int = 30,
    session: AsyncSession = Depends(get_async_session),
    current_user: User = Depends(get_admin_user),
):
    clinic_id = current_user.clinic_id
    since = date.today() - timedelta(days=period)

    # Funnel counts
    sent_count = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status.in_([MessageStatus.sent, MessageStatus.delivered]),
            ScheduledMessage.sent_at >= since,
        )
    ) or 0

    delivered_count = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status == MessageStatus.delivered,
            ScheduledMessage.sent_at >= since,
        )
    ) or 0

    responded_count = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status.in_([MessageStatus.sent, MessageStatus.delivered]),
            ScheduledMessage.sent_at >= since,
            ScheduledMessage.response.isnot(None),
        )
    ) or 0

    positive_count = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.sent_at >= since,
            ScheduledMessage.response == "positive",
        )
    ) or 0

    returned_count = await session.scalar(
        select(func.count(ScheduledMessage.id)).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.sent_at >= since,
            ScheduledMessage.lead_status == "returned",
        )
    ) or 0

    # Revenue via JOINs
    potential_revenue = await session.scalar(
        select(func.coalesce(func.sum(ProcedureType.price), 0))
        .select_from(ScheduledMessage)
        .join(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .join(ProcedureType, ProcedureRecord.procedure_type_id == ProcedureType.id)
        .where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.sent_at >= since,
            ScheduledMessage.response == "positive",
        )
    ) or 0

    confirmed_revenue = await session.scalar(
        select(func.coalesce(func.sum(ProcedureType.price), 0))
        .select_from(ScheduledMessage)
        .join(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .join(ProcedureType, ProcedureRecord.procedure_type_id == ProcedureType.id)
        .where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.sent_at >= since,
            ScheduledMessage.lead_status == "returned",
        )
    ) or 0

    response_rate = (responded_count / sent_count * 100) if sent_count > 0 else 0
    conversion_rate = (positive_count / responded_count * 100) if responded_count > 0 else 0

    # Ranking by procedure type
    ranking_result = await session.execute(
        select(
            ProcedureType.name,
            ProcedureType.price,
            func.count(ScheduledMessage.id).label("sent"),
            func.count(ScheduledMessage.id).filter(ScheduledMessage.response == "positive").label("positive"),
            func.count(ScheduledMessage.id).filter(ScheduledMessage.lead_status == "returned").label("returned"),
            func.coalesce(func.sum(ProcedureType.price).filter(ScheduledMessage.response == "positive"), 0).label("potential_revenue"),
            func.coalesce(func.sum(ProcedureType.price).filter(ScheduledMessage.lead_status == "returned"), 0).label("confirmed_revenue"),
        )
        .select_from(ScheduledMessage)
        .join(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .join(ProcedureType, ProcedureRecord.procedure_type_id == ProcedureType.id)
        .where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.status.in_([MessageStatus.sent, MessageStatus.delivered]),
            ScheduledMessage.sent_at >= since,
        )
        .group_by(ProcedureType.id, ProcedureType.name, ProcedureType.price)
        .order_by(func.coalesce(func.sum(ProcedureType.price).filter(ScheduledMessage.response == "positive"), 0).desc())
    )
    ranking = [
        {
            "procedure": row.name,
            "price": row.price or 0,
            "sent": row.sent,
            "positive": row.positive,
            "returned": row.returned,
            "potential_revenue": row.potential_revenue,
            "confirmed_revenue": row.confirmed_revenue,
        }
        for row in ranking_result.all()
    ]

    return {
        "period_days": period,
        "funnel": {
            "sent": sent_count,
            "delivered": delivered_count,
            "responded": responded_count,
            "positive": positive_count,
            "returned": returned_count,
        },
        "potential_revenue": potential_revenue,
        "confirmed_revenue": confirmed_revenue,
        "response_rate": round(response_rate, 1),
        "conversion_rate": round(conversion_rate, 1),
        "ranking": ranking,
    }
