from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.database.models import TicketPriority, TicketSource, TicketStatus
from app.schemas.customer_schema import CustomerResponse
from app.schemas.message_schema import MessageResponse


class TicketCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    customer_id: int
    subject: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    status: TicketStatus = TicketStatus.OPEN
    priority: TicketPriority = TicketPriority.MEDIUM
    source: TicketSource = TicketSource.MANUAL
    gmail_thread_id: str | None = Field(default=None, max_length=255)


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    priority: TicketPriority | None = None


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    subject: str
    description: str
    status: TicketStatus
    priority: TicketPriority
    source: TicketSource
    gmail_thread_id: str | None
    awaiting_response: bool = False
    pending_review: bool = False
    created_at: datetime
    updated_at: datetime


class TicketDetailResponse(TicketResponse):
    customer: CustomerResponse
    messages: list[MessageResponse]


class TicketListResponse(BaseModel):
    items: list[TicketResponse]
    total: int
    skip: int
    limit: int


class DashboardStatsResponse(BaseModel):
    total_tickets: int
    open_tickets: int
    pending_tickets: int
    resolved_tickets: int
    total_customers: int


class AnalyticsVolumePoint(BaseModel):
    date: str
    count: int


class DashboardAnalyticsResponse(BaseModel):
    volume_14d: list[AnalyticsVolumePoint]
    tickets_last_14d: int
    tickets_prev_14d: int
    status_distribution: dict[str, int]
    priority_distribution: dict[str, int]
    new_customers_14d: int
    new_customers_prev_14d: int
