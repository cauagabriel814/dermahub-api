import uuid
from typing import Any

from pydantic import BaseModel


class MessageTemplateCreate(BaseModel):
    name: str
    content: str
    message_type: str = "text"       # text | buttons | carousel
    components: dict[str, Any] | None = None


class MessageTemplateUpdate(BaseModel):
    name: str | None = None
    content: str | None = None
    message_type: str | None = None
    components: dict[str, Any] | None = None
    active: bool | None = None


class MessageTemplateResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    name: str
    content: str
    message_type: str
    components: dict[str, Any] | None
    active: bool

    model_config = {"from_attributes": True}
