import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.scheduled_message import MessageStatus


class ScheduledMessageResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    patient_id: uuid.UUID
    procedure_record_id: uuid.UUID
    automation_rule_id: uuid.UUID
    content: str
    scheduled_for: datetime
    status: MessageStatus
    sent_at: datetime | None
    failure_reason: str | None
    patient_name: str | None = None
    patient_phone: str | None = None
    procedure_name: str | None = None

    model_config = {"from_attributes": True}


class ScheduledMessageUpdate(BaseModel):
    scheduled_for: datetime | None = None
    status: MessageStatus | None = None
