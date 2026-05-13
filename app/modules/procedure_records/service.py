import uuid
from datetime import date, timedelta, timezone, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation_rule import AutomationRule, EventType
from app.models.message_template import MessageTemplate
from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.procedure_type import ProcedureType
from app.models.scheduled_message import MessageStatus, ScheduledMessage

from .schemas import ProcedureRecordCreate, ProcedureRecordUpdate


def _render_template(content: str, patient_name: str, procedure_name: str, proc_date: date) -> str:
    return (
        content
        .replace("{nome}", patient_name)
        .replace("{procedimento}", procedure_name)
        .replace("{data}", proc_date.strftime("%d/%m/%Y"))
    )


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

    # Update patient last_procedure_date
    patient_result = await session.execute(
        select(Patient).where(Patient.id == data.patient_id)
    )
    patient = patient_result.scalar_one_or_none()
    if patient:
        patient.last_procedure_date = data.procedure_date

    # Flush to get record.id before scheduling messages
    await session.flush()

    # Fetch procedure type name for template rendering
    pt_result = await session.execute(
        select(ProcedureType).where(ProcedureType.id == data.procedure_type_id)
    )
    procedure_type = pt_result.scalar_one_or_none()
    procedure_name = procedure_type.name if procedure_type else ""
    patient_name = patient.full_name if patient else ""

    # Fetch active automation rules for this clinic + procedure type
    rules_result = await session.execute(
        select(AutomationRule).where(
            AutomationRule.clinic_id == clinic_id,
            AutomationRule.procedure_type_id == data.procedure_type_id,
            AutomationRule.active == True,  # noqa: E712
        )
    )
    rules = list(rules_result.scalars().all())

    for rule in rules:
        # Fetch the message template
        tpl_result = await session.execute(
            select(MessageTemplate).where(MessageTemplate.id == rule.message_template_id)
        )
        template = tpl_result.scalar_one_or_none()
        if not template or not template.active:
            continue

        content = _render_template(template.content, patient_name, procedure_name, data.procedure_date)

        # Calculate scheduled_for
        if rule.event_type == EventType.post_procedure:
            trigger_date = data.procedure_date + timedelta(days=rule.trigger_offset_days)
        else:
            # recall: offset from procedure date (recall_days handled by automation rule's offset)
            trigger_date = data.procedure_date + timedelta(days=rule.trigger_offset_days)

        scheduled_for = datetime(
            trigger_date.year, trigger_date.month, trigger_date.day,
            9, 0, 0, tzinfo=timezone.utc
        )

        scheduled_msg = ScheduledMessage(
            clinic_id=clinic_id,
            patient_id=data.patient_id,
            procedure_record_id=record.id,
            automation_rule_id=rule.id,
            content=content,
            scheduled_for=scheduled_for,
            status=MessageStatus.pending,
        )
        session.add(scheduled_msg)

    # Detect return: if patient had a positive lead for this procedure type, mark as returned
    lead_result = await session.execute(
        select(ScheduledMessage).where(
            ScheduledMessage.patient_id == data.patient_id,
            ScheduledMessage.response == "positive",
            ScheduledMessage.lead_status.in_(["waiting", "contacted", "scheduled"]),
        )
        .join(ProcedureRecord, ScheduledMessage.procedure_record_id == ProcedureRecord.id)
        .where(ProcedureRecord.procedure_type_id == data.procedure_type_id)
    )
    open_leads = list(lead_result.scalars().all())
    for lead in open_leads:
        lead.lead_status = "returned"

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


async def update_procedure_record(
    session: AsyncSession, record: ProcedureRecord, data: ProcedureRecordUpdate
) -> ProcedureRecord:
    old_date = record.procedure_date
    payload = data.model_dump(exclude_none=True)
    for k, v in payload.items():
        setattr(record, k, v)

    new_date = record.procedure_date
    # If date changed, reschedule pending messages tied to this record.
    # Already-sent/delivered/failed/cancelled messages stay as-is (history).
    if "procedure_date" in payload and old_date != new_date:
        sm_result = await session.execute(
            select(ScheduledMessage)
            .where(
                ScheduledMessage.procedure_record_id == record.id,
                ScheduledMessage.status == MessageStatus.pending,
            )
        )
        pending = list(sm_result.scalars().all())
        for sm in pending:
            rule_result = await session.execute(
                select(AutomationRule).where(AutomationRule.id == sm.automation_rule_id)
            )
            rule = rule_result.scalar_one_or_none()
            if not rule:
                continue
            trigger_date = new_date + timedelta(days=rule.trigger_offset_days)
            sm.scheduled_for = datetime(
                trigger_date.year, trigger_date.month, trigger_date.day,
                9, 0, 0, tzinfo=timezone.utc,
            )

    await session.commit()
    await session.refresh(record)
    return record


async def delete_procedure_record(
    session: AsyncSession, record: ProcedureRecord
) -> None:
    """Delete a procedure record.

    - Pending scheduled messages are deleted (would never be sent anyway).
    - For sent/delivered scheduled messages, we detach message_logs (set
      scheduled_message_id = NULL) so logs survive, then delete the
      scheduled_messages, then the record itself.
    """
    from sqlalchemy import delete as sql_delete, update as sql_update
    from app.models.message_log import MessageLog

    # Get all scheduled messages for this record
    sm_result = await session.execute(
        select(ScheduledMessage.id).where(ScheduledMessage.procedure_record_id == record.id)
    )
    sm_ids = [r[0] for r in sm_result.all()]

    if sm_ids:
        # Preserve message_logs history by detaching them
        await session.execute(
            sql_update(MessageLog)
            .where(MessageLog.scheduled_message_id.in_(sm_ids))
            .values(scheduled_message_id=None)
        )
        # Now delete the scheduled_messages
        await session.execute(
            sql_delete(ScheduledMessage).where(ScheduledMessage.id.in_(sm_ids))
        )

    await session.delete(record)
    await session.commit()
