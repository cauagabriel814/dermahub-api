import uuid
from datetime import date

from pydantic import BaseModel


class ProcedureRecordCreate(BaseModel):
    patient_id: uuid.UUID
    procedure_type_id: uuid.UUID
    procedure_date: date
    notes: str | None = None


class ProcedureRecordResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    patient_id: uuid.UUID
    procedure_type_id: uuid.UUID
    procedure_date: date
    notes: str | None
    created_by_user_id: uuid.UUID

    model_config = {"from_attributes": True}
