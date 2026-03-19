import uuid

from pydantic import BaseModel


class ProcedureTypeCreate(BaseModel):
    name: str
    default_recall_days: int
    price: int | None = None


class ProcedureTypeUpdate(BaseModel):
    name: str | None = None
    default_recall_days: int | None = None
    price: int | None = None
    active: bool | None = None


class ProcedureTypeResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    name: str
    default_recall_days: int
    price: int | None
    active: bool

    model_config = {"from_attributes": True}
