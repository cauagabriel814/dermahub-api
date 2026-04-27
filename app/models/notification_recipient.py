import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


DEFAULT_TEMPLATE = (
    "🔔 *Lead de Recall*\n"
    "{patient_name} respondeu SIM!\n\n"
    "Procedimento: {procedure_name}\n"
    "Telefone: {patient_phone}\n\n"
    "Procurar agendar pelo WhatsApp."
)


class NotificationRecipient(Base):
    """Phone number that receives notifications when patients respond
    positively to recall messages.
    """

    __tablename__ = "notification_recipients"

    clinic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("clinics.id"))
    name: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(32))
    message_template: Mapped[str] = mapped_column(Text, default=DEFAULT_TEMPLATE)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
