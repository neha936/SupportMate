import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.database.models import AIDraftStatus, Customer, Ticket
from app.database.repositories.ai_draft_repository import AIDraftRepository
from app.dependencies import get_db_session, get_gmail_client, get_knowledge_service
from app.integrations.gmail_client import GmailClient
from app.schemas.ai_schema import (
    AIDraftResponse,
    AIDraftUpdate,
    AutoReplySetting,
    DraftGenerateResponse,
    NotificationItem,
    RejectRequest,
    ReviewQueueItem,
    SendDraftResponse,
)
from app.services.ai_agent_service import AIAgentService
from app.services.draft_send_service import DraftSendService
from app.services.knowledge_service import KnowledgeService
from app.services.settings_service import auto_reply_enabled, set_auto_reply_enabled

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["AI Support Agent"])


@router.get("/auto-reply", response_model=AutoReplySetting)
def get_auto_reply(db: Session = Depends(get_db_session)):
    """Current effective auto-reply (auto-send) setting."""
    return AutoReplySetting(enabled=auto_reply_enabled(db))


@router.put("/auto-reply", response_model=AutoReplySetting)
def update_auto_reply(body: AutoReplySetting, db: Session = Depends(get_db_session)):
    """Toggle autonomous auto-send live. Persisted in app_settings."""
    set_auto_reply_enabled(db, body.enabled)
    return AutoReplySetting(enabled=auto_reply_enabled(db))


def _to_response(draft) -> AIDraftResponse:
    return AIDraftResponse(
        id=draft.id, ticket_id=draft.ticket_id, reply_text=draft.reply_text,
        intent=draft.intent, intent_confidence=draft.intent_confidence,
        summary=draft.summary,
        sources=json.loads(draft.sources) if draft.sources else [],
        tool_summary=json.loads(draft.tool_summary) if draft.tool_summary else [],
        requires_human=draft.requires_human, status=draft.status.value,
        error_message=draft.error_message,
        approved_at=draft.approved_at, rejected_at=draft.rejected_at,
        rejection_reason=draft.rejection_reason, sent_at=draft.sent_at,
        sent_gmail_message_id=draft.sent_gmail_message_id,
        send_error=draft.send_error,
        created_at=draft.created_at, updated_at=draft.updated_at,
    )


def _agent(db: Session = Depends(get_db_session),
           knowledge: KnowledgeService = Depends(get_knowledge_service)) -> AIAgentService:
    return AIAgentService(db, knowledge=knowledge)


def _send_service(
    db: Session = Depends(get_db_session),
    gmail_client: GmailClient = Depends(get_gmail_client),
) -> DraftSendService:
    return DraftSendService(db, gmail_client=gmail_client)


@router.get("/health")
def ai_health(db: Session = Depends(get_db_session)):
    """Diagnostics for demo warm-up: DB, Gemini key, active models, sync state."""
    from sqlalchemy import text
    from app.config import settings

    checks = {"database": "ok", "gemini_api_key": bool(settings.google_api_key)}
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        checks["database"] = f"error: {exc}"
    return {
        "status": "ok" if checks["database"] == "ok" and checks["gemini_api_key"] else "degraded",
        "checks": checks,
        "gemini_model": settings.gemini_model,
        "embedding_model": settings.embedding_model,
        "auto_reply_enabled": auto_reply_enabled(db),
        "background_sync": settings.gmail_background_sync_enabled,
        "sync_interval_seconds": settings.gmail_sync_interval_seconds,
    }


@router.post("/tickets/{ticket_id}/draft", response_model=DraftGenerateResponse,
             status_code=status.HTTP_201_CREATED)
def generate_draft(ticket_id: int, agent: AIAgentService = Depends(_agent)):
    try:
        draft, meta = agent.generate_draft(ticket_id)
    except NotFoundError:
        raise
    except Exception as exc:
        # Log the full traceback server-side, surface a short actionable detail
        # to the client, and store a visible error state on the draft record.
        logger.exception("Draft generation failed for ticket %s", ticket_id)
        detail = str(exc)[:300] or exc.__class__.__name__
        repo = AIDraftRepository(agent.db)
        error_draft = repo.create(
            ticket_id=ticket_id,
            reply_text="",
            intent="general_inquiry",
            intent_confidence=0.0,
            summary="Draft generation failed.",
            status=AIDraftStatus.PENDING_REVIEW,
            error_message=f"AI draft generation failed: {detail}",
        )
        return DraftGenerateResponse(draft=_to_response(error_draft),
                                     error_detail=detail)
    return DraftGenerateResponse(
        draft=_to_response(draft),
        intent=meta["intent"],
        rag_sources=meta["sources"],
        tool_results=[{"tool": e["tool"], "result": e["result"]}
                      for e in meta["tool_results"]],
    )


@router.get("/notifications", response_model=list[NotificationItem])
def list_notifications(db: Session = Depends(get_db_session), limit: int = 50):
    """Unified activity feed: AI auto-replies, held drafts, and send failures."""
    drafts = AIDraftRepository(db).list_recent(limit=limit)
    ticket_ids = {d.ticket_id for d in drafts}
    tickets = {
        t.id: t for t in db.query(Ticket).filter(Ticket.id.in_(ticket_ids)).all()
    } if ticket_ids else {}
    customer_ids = {t.customer_id for t in tickets.values()}
    customers = {
        c.id: c for c in db.query(Customer).filter(Customer.id.in_(customer_ids)).all()
    } if customer_ids else {}

    items: list[NotificationItem] = []
    for d in drafts:
        status_val = d.status.value if hasattr(d.status, "value") else str(d.status)
        ntype = None
        if d.auto_sent and status_val == AIDraftStatus.SENT.value:
            ntype = "auto_reply"
            message = "AI auto-replied to the customer"
        elif status_val in (AIDraftStatus.PENDING_REVIEW.value, AIDraftStatus.EDITED.value):
            ntype = "needs_review"
            message = "Draft held for human review"
        elif status_val == AIDraftStatus.FAILED.value:
            ntype = "send_failed"
            message = f"Reply send failed: {d.send_error or 'unknown error'}"
        else:
            continue
        ticket = tickets.get(d.ticket_id)
        customer = customers.get(ticket.customer_id) if ticket else None
        items.append(NotificationItem(
            id=f"draft-{d.id}-{ntype}",
            type=ntype,
            ticket_id=d.ticket_id,
            ticket_subject=ticket.subject if ticket else None,
            customer_email=customer.email if customer else None,
            message=message,
            created_at=d.sent_at or d.updated_at or d.created_at,
        ))
    items.sort(key=lambda i: i.created_at or datetime.min, reverse=True)
    return items


@router.get("/review-queue", response_model=list[ReviewQueueItem])
def list_review_queue(db: Session = Depends(get_db_session)):
    """Drafts awaiting human review (pending_review/edited), newest first."""
    drafts = AIDraftRepository(db).list_pending_review()
    ticket_ids = {d.ticket_id for d in drafts}
    tickets = {
        t.id: t for t in db.query(Ticket).filter(Ticket.id.in_(ticket_ids)).all()
    } if ticket_ids else {}
    customer_ids = {t.customer_id for t in tickets.values()}
    customers = {
        c.id: c for c in db.query(Customer).filter(Customer.id.in_(customer_ids)).all()
    } if customer_ids else {}
    items = []
    for d in drafts:
        ticket = tickets.get(d.ticket_id)
        customer = customers.get(ticket.customer_id) if ticket else None
        items.append(ReviewQueueItem(
            draft_id=d.id,
            ticket_id=d.ticket_id,
            ticket_subject=ticket.subject if ticket else None,
            customer_email=customer.email if customer else None,
            priority=(
                ticket.priority.value
                if ticket and hasattr(ticket.priority, "value")
                else (str(ticket.priority) if ticket else None)
            ),
            draft_status=d.status.value if hasattr(d.status, "value") else str(d.status),
            requires_human=bool(d.requires_human),
            created_at=d.created_at,
        ))
    return items


@router.get("/tickets/{ticket_id}/drafts", response_model=list[AIDraftResponse])
def list_drafts(ticket_id: int, db: Session = Depends(get_db_session)):
    drafts = AIDraftRepository(db).list_for_ticket(ticket_id)
    return [_to_response(d) for d in drafts]


@router.get("/drafts/{draft_id}", response_model=AIDraftResponse)
def get_draft(draft_id: int, db: Session = Depends(get_db_session)):
    draft = AIDraftRepository(db).get(draft_id)
    if draft is None:
        raise NotFoundError("Draft not found.")
    return _to_response(draft)


@router.patch("/drafts/{draft_id}", response_model=AIDraftResponse)
def update_draft(draft_id: int, payload: AIDraftUpdate,
                 db: Session = Depends(get_db_session)):
    repo = AIDraftRepository(db)
    draft = repo.get(draft_id)
    if draft is None:
        raise NotFoundError("Draft not found.")
    status_val = None
    if payload.status:
        try:
            status_val = AIDraftStatus(payload.status)
        except ValueError as exc:
            raise ValidationError(f"Invalid status: {payload.status}") from exc
    draft = repo.update(draft, reply_text=payload.reply_text, status=status_val)
    return _to_response(draft)


@router.post("/drafts/{draft_id}/regenerate", response_model=DraftGenerateResponse,
             status_code=status.HTTP_201_CREATED)
def regenerate_draft(draft_id: int, agent: AIAgentService = Depends(_agent)):
    try:
        draft, meta = agent.regenerate(draft_id)
    except NotFoundError:
        raise
    except Exception:
        return DraftGenerateResponse(draft=_to_response(
            AIDraftRepository(agent.db).get(draft_id)))
    return DraftGenerateResponse(
        draft=_to_response(draft), intent=meta["intent"],
        rag_sources=meta["sources"],
        tool_results=[{"tool": e["tool"], "result": e["result"]}
                      for e in meta["tool_results"]],
    )


@router.post("/drafts/{draft_id}/approve", response_model=AIDraftResponse)
def approve_draft(
    draft_id: int,
    service: DraftSendService = Depends(_send_service),
) -> AIDraftResponse:
    return _to_response(service.approve(draft_id))


@router.post("/drafts/{draft_id}/reject", response_model=AIDraftResponse)
def reject_draft(
    draft_id: int,
    payload: RejectRequest,
    service: DraftSendService = Depends(_send_service),
) -> AIDraftResponse:
    return _to_response(service.reject(draft_id, reason=payload.reason))


@router.post("/drafts/{draft_id}/send", response_model=SendDraftResponse)
def send_draft(
    draft_id: int,
    service: DraftSendService = Depends(_send_service),
) -> SendDraftResponse:
    draft, info = service.send(draft_id)
    return SendDraftResponse(
        draft=_to_response(draft),
        gmail_message_id=info["gmail_message_id"],
        gmail_thread_id=info["gmail_thread_id"],
        recipient=info["recipient"],
    )
