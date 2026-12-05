from datetime import datetime

from pydantic import BaseModel, Field


class IntentClassification(BaseModel):
    intent: str = "general_inquiry"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    summary: str = ""
    requires_additional_info: bool = False
    needs_human_agent: bool = False


class AIDraftResponse(BaseModel):
    id: int
    ticket_id: int
    reply_text: str
    intent: str
    intent_confidence: float
    summary: str | None = None
    sources: list[dict] = []
    tool_summary: list[dict] = []
    requires_human: bool = False
    status: str
    error_message: str | None = None
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None
    sent_at: datetime | None = None
    sent_gmail_message_id: str | None = None
    send_error: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AIDraftUpdate(BaseModel):
    reply_text: str | None = None
    status: str | None = Field(
        default=None,
        pattern="^(pending_review|edited|approved|rejected)$",
    )


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class SendDraftResponse(BaseModel):
    draft: AIDraftResponse
    gmail_message_id: str
    gmail_thread_id: str
    recipient: str


class ToolCallRequest(BaseModel):
    name: str
    arguments: dict = {}


class DraftGenerateResponse(BaseModel):
    draft: AIDraftResponse
    intent: IntentClassification | None = None
    rag_sources: list[dict] = []
    tool_results: list[dict] = []
    error_detail: str | None = None


class ReviewQueueItem(BaseModel):
    draft_id: int
    ticket_id: int
    ticket_subject: str | None = None
    customer_email: str | None = None
    priority: str | None = None
    draft_status: str
    requires_human: bool = False
    created_at: datetime | None = None


class AutoReplySetting(BaseModel):
    enabled: bool


class NotificationItem(BaseModel):
    id: str
    type: str  # auto_reply | needs_review | send_failed
    ticket_id: int
    ticket_subject: str | None = None
    customer_email: str | None = None
    message: str
    created_at: datetime | None = None
