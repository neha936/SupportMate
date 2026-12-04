from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GmailAuthUrlResponse(BaseModel):
    auth_url: str
    state: str


class GmailCallbackResponse(BaseModel):
    connected: bool
    email: str | None = None
    message: str


class GmailDisconnectResponse(BaseModel):
    connected: bool
    message: str


class GmailStatusResponse(BaseModel):
    connected: bool
    email: str | None = None
    connected_at: datetime | None = None
    last_sync_at: datetime | None = None
    last_sync_status: str | None = None
    last_sync_error: str | None = None
    sync_in_progress: bool = False
    background_sync_enabled: bool
    sync_interval_seconds: int
    granted_scopes: list[str] = []
    required_scopes: list[str] = []
    missing_scopes: list[str] = []


class GmailSyncRequest(BaseModel):
    query: str | None = Field(default=None, max_length=255)
    max_results: int | None = Field(default=None, ge=1, le=100)


class GmailSyncResponse(BaseModel):
    status: str
    emails_fetched: int
    tickets_created: int
    messages_added: int
    duplicates_skipped: int
    started_at: datetime
    completed_at: datetime


class SyncHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trigger_type: str
    status: str
    search_query: str | None
    emails_fetched: int
    tickets_created: int
    messages_added: int
    duplicates_skipped: int
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None


class SyncHistoryListResponse(BaseModel):
    items: list[SyncHistoryItem]
    total: int
