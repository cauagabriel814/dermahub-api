from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Clinic(Base):
    __tablename__ = "clinics"

    name: Mapped[str] = mapped_column(String(255))
    whatsapp_number: Mapped[str] = mapped_column(String(20))
    timezone: Mapped[str] = mapped_column(String(50), default="America/Sao_Paulo")
