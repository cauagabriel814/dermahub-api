import uuid

from pydantic import BaseModel

from app.models.automation_rule import EventType


class AutomationRuleCreate(BaseModel):
    procedure_type_id: uuid.UUID
    name: str
    trigger_offset_days: int
    message_template_id: uuid.UUID
    event_type: EventType = EventType.post_procedure
    sort_order: int = 0


class AutomationRuleUpdate(BaseModel):
    name: str | None = None
    trigger_offset_days: int | None = None
    message_template_id: uuid.UUID | None = None
    event_type: EventType | None = None
    sort_order: int | None = None
    active: bool | None = None


class AutomationRuleResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    procedure_type_id: uuid.UUID
    name: str
    trigger_offset_days: int
    message_template_id: uuid.UUID
    event_type: EventType
    sort_order: int
    active: bool

    model_config = {"from_attributes": True}
