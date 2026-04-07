"""Celery task: dispatch pending scheduled messages via WhatsApp."""
import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.integrations.whatsapp.uazapi import UazAPIProvider
from app.models.automation_rule import AutomationRule
from app.models.message_log import MessageDirection, MessageLog
from app.models.message_template import MessageTemplate
from app.models.patient import Patient
from app.models.scheduled_message import MessageStatus, ScheduledMessage
from app.workers.celery_app import celery_app


@celery_app.task(name="workers.send_due_messages", bind=True, max_retries=3)
def send_due_messages(self):
    asyncio.run(_send_due_messages())


async def _send_due_messages():
    # Create a fresh engine + session per invocation to avoid event loop conflicts
    engine = create_async_engine(settings.DATABASE_URL, echo=False, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    provider = UazAPIProvider()
    now = datetime.now(timezone.utc)

    try:
        async with session_factory() as session:
            result = await session.execute(
                select(ScheduledMessage).where(
                    ScheduledMessage.status == MessageStatus.pending,
                    ScheduledMessage.scheduled_for <= now,
                )
            )
            messages = list(result.scalars().all())

            for msg in messages:
                # Fetch patient phone
                patient_result = await session.execute(
                    select(Patient).where(Patient.id == msg.patient_id)
                )
                patient = patient_result.scalar_one_or_none()
                if not patient:
                    msg.status = MessageStatus.failed
                    msg.failure_reason = "Patient not found"
                    continue

                # Get message type and components from template via automation rule
                message_type = "text"
                components = None
                if msg.automation_rule_id:
                    rule_result = await session.execute(
                        select(AutomationRule).where(AutomationRule.id == msg.automation_rule_id)
                    )
                    rule = rule_result.scalar_one_or_none()
                    if rule and rule.message_template_id:
                        tpl_result = await session.execute(
                            select(MessageTemplate).where(MessageTemplate.id == rule.message_template_id)
                        )
                        tpl = tpl_result.scalar_one_or_none()
                        if tpl:
                            message_type = tpl.message_type or "text"
                            components = tpl.components

                outcome = await provider.send_message(patient.phone, msg.content, message_type, components)

                if outcome.success:
                    msg.status = MessageStatus.sent
                    msg.sent_at = datetime.now(timezone.utc)
                    msg.failure_reason = None
                    log = MessageLog(
                        clinic_id=msg.clinic_id,
                        patient_id=msg.patient_id,
                        scheduled_message_id=msg.id,
                        direction=MessageDirection.outbound,
                        content=msg.content,
                        provider_message_id=outcome.provider_message_id,
                        sent_at=msg.sent_at,
                        delivery_status="sent",
                    )
                    session.add(log)
                else:
                    msg.status = MessageStatus.failed
                    msg.failure_reason = outcome.error

            await session.commit()
    finally:
        await engine.dispose()
