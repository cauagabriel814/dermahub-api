import uuid

from pydantic import BaseModel

from app.models.notification_recipient import DEFAULT_TEMPLATE


class NotificationRecipientCreate(BaseModel):
    name: str
    phone: str
    message_template: str | None = None
    active: bool = True


class NotificationRecipientUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    message_template: str | None = None
    active: bool | None = None


class NotificationRecipientResponse(BaseModel):
    id: uuid.UUID
    clinic_id: uuid.UUID
    name: str
    phone: str
    message_template: str
    active: bool

    model_config = {"from_attributes": True}


class DefaultTemplateResponse(BaseModel):
    template: str = DEFAULT_TEMPLATE
