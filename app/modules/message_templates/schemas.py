import uuid

from pydantic import BaseModel


class MessageTemplateCreate(BaseModel):
    name: str
    content: str


class MessageTemplateUpdate(BaseModel):
    name: str | None = None
    content: str | None = None
    active: bool | None = None


class MessageTemplateResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    name: str
    content: str
    active: bool

    model_config = {"from_attributes": True}
