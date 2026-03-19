import uuid
from datetime import date, datetime

from pydantic import BaseModel


class PatientCreate(BaseModel):
    full_name: str
    phone: str
    email: str | None = None
    notes: str | None = None


class PatientUpdate(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None


class PatientResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    full_name: str
    phone: str
    email: str | None
    notes: str | None
    last_procedure_date: date | None
    updated_at: datetime

    model_config = {"from_attributes": True}


class PatientListResponse(BaseModel):
    items: list[PatientResponse]
    total: int
