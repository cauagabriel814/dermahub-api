import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.procedure_type import ProcedureType
from app.models.scheduled_message import MessageStatus, ScheduledMessage

from .schemas import ScheduledMessageUpdate


async def list_scheduled_messages(
    session: AsyncSession,
    clinic_id: uuid.UUID,
    patient_id: uuid.UUID | None = None,
    status: MessageStatus | None = None,
    skip: int = 0,
    limit: int = 50,
) -> list[dict]:
    q = (
        select(
            ScheduledMessage,
            Patient.full_name.label("patient_name"),
            Patient.phone.label("patient_phone"),
            ProcedureType.name.label("procedure_name"),
        )
        .join(Patient, ScheduledMessage.patient_id == Patient.id)
        .outerjoin(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .outerjoin(ProcedureType, ProcedureRecord.procedure_type_id == ProcedureType.id)
        .where(ScheduledMessage.clinic_id == clinic_id)
    )
    if patient_id:
        q = q.where(ScheduledMessage.patient_id == patient_id)
    if status:
        q = q.where(ScheduledMessage.status == status)
    result = await session.execute(
        q.order_by(ScheduledMessage.scheduled_for.desc()).offset(skip).limit(limit)
    )
    rows = result.all()
    return [
        {
            **{c.key: getattr(row[0], c.key) for c in ScheduledMessage.__table__.columns},
            "patient_name": row.patient_name,
            "patient_phone": row.patient_phone,
            "procedure_name": row.procedure_name,
        }
        for row in rows
    ]


async def get_scheduled_message(
    session: AsyncSession, clinic_id: uuid.UUID, message_id: uuid.UUID
) -> ScheduledMessage | None:
    result = await session.execute(
        select(ScheduledMessage).where(
            ScheduledMessage.clinic_id == clinic_id,
            ScheduledMessage.id == message_id,
        )
    )
    return result.scalar_one_or_none()


async def update_scheduled_message(
    session: AsyncSession, msg: ScheduledMessage, data: ScheduledMessageUpdate
) -> ScheduledMessage:
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(msg, k, v)
    # Clear failure_reason when resetting to pending
    if data.status == MessageStatus.pending:
        msg.failure_reason = None
        msg.sent_at = None
    await session.commit()
    await session.refresh(msg)
    return msg


async def get_pending_due_messages(
    session: AsyncSession,
) -> list[ScheduledMessage]:
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(ScheduledMessage).where(
            ScheduledMessage.status == MessageStatus.pending,
            ScheduledMessage.scheduled_for <= now,
        )
    )
    return list(result.scalars().all())
