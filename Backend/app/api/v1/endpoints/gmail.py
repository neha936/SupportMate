from fastapi import APIRouter, Body, Depends, Query

from app.core.exceptions import GmailAuthError
from app.dependencies import get_gmail_sync_service
from app.schemas.gmail_schema import (
    GmailAuthUrlResponse,
    GmailCallbackResponse,
    GmailDisconnectResponse,
    GmailStatusResponse,
    GmailSyncRequest,
    GmailSyncResponse,
    SyncHistoryListResponse,
)
from app.services.gmail_sync_service import GmailSyncService

router = APIRouter(prefix="/gmail", tags=["Gmail"])


@router.get("/auth-url", response_model=GmailAuthUrlResponse)
def get_gmail_auth_url(
    service: GmailSyncService = Depends(get_gmail_sync_service),
) -> GmailAuthUrlResponse:
    return service.get_auth_url()


@router.get("/callback", response_model=GmailCallbackResponse)
def gmail_oauth_callback(
    code: str | None = Query(default=None),
    error: str | None = Query(default=None),
    service: GmailSyncService = Depends(get_gmail_sync_service),
) -> GmailCallbackResponse:
    if error:
        raise GmailAuthError(f"Google OAuth authorization failed: {error}")
    if not code:
        raise GmailAuthError("Missing authorization code in Google OAuth callback.")
    return service.handle_oauth_callback(code=code)


@router.get("/status", response_model=GmailStatusResponse)
def get_gmail_status(
    service: GmailSyncService = Depends(get_gmail_sync_service),
) -> GmailStatusResponse:
    return service.get_status()


@router.post("/disconnect", response_model=GmailDisconnectResponse)
def disconnect_gmail(
    service: GmailSyncService = Depends(get_gmail_sync_service),
) -> GmailDisconnectResponse:
    return service.disconnect()


@router.post("/sync", response_model=GmailSyncResponse)
def sync_gmail(
    payload: GmailSyncRequest | None = Body(default=None),
    service: GmailSyncService = Depends(get_gmail_sync_service),
) -> GmailSyncResponse:
    search_query = payload.query if payload else None
    max_results = payload.max_results if payload else None
    return service.sync_emails(
        search_query=search_query,
        max_results=max_results,
        trigger_type="manual",
    )


@router.get("/sync-history", response_model=SyncHistoryListResponse)
def get_gmail_sync_history(
    limit: int = Query(default=20, ge=1, le=100),
    service: GmailSyncService = Depends(get_gmail_sync_service),
) -> SyncHistoryListResponse:
    return service.get_sync_history(limit=limit)
