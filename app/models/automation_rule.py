import enum
import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EventType(str, enum.Enum):
    post_procedure = "post_procedure"
    recall = "recall"


class AutomationRule(Base):
    __tablename__ = "automation_rules"

    clinic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clinics.id"))
    procedure_type_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("procedure_types.id"))
    name: Mapped[str] = mapped_column(String(255))
    trigger_offset_days: Mapped[int] = mapped_column(Integer)
    message_template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("message_templates.id"))
    event_type: Mapped[EventType] = mapped_column(Enum(EventType), default=EventType.post_procedure)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
