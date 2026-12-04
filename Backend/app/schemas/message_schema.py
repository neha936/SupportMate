from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.database.models import SenderType


class MessageCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sender_type: SenderType
    sender_email: EmailStr | None = None
    body: str = Field(..., min_length=1)


class ManualReplyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    body: str = Field(..., min_length=1, max_length=10000)


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    sender_type: SenderType
    sender_email: str | None
    body: str
    gmail_message_id: str | None = None
    gmail_thread_id: str | None = None
    created_at: datetime
