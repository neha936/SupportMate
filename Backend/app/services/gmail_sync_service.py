import logging
import re
import threading

from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import ConflictError, GmailAPIError, GmailAuthError
from app.database.models import (
    AIDraftStatus,
    SenderType,
    TicketPriority,
    TicketSource,
    TicketStatus,
    utc_now,
)
from app.database.repositories.customer_repository import CustomerRepository
from app.database.repositories.gmail_repository import GmailRepository
from app.database.repositories.message_repository import MessageRepository
from app.database.repositories.ticket_repository import TicketRepository
from app.integrations.gmail_client import GMAIL_SCOPES, GmailClient
from app.schemas.gmail_schema import (
    GmailAuthUrlResponse,
    GmailCallbackResponse,
    GmailDisconnectResponse,
    GmailStatusResponse,
    GmailSyncResponse,
    SyncHistoryItem,
    SyncHistoryListResponse,
)

_sync_lock = threading.Lock()
logger = logging.getLogger(__name__)


def is_sync_in_progress() -> bool:
    """Return True if a Gmail synchronization job is currently running."""
    return _sync_lock.locked()


class GmailSyncService:
    """Coordinates Gmail OAuth lifecycle and email-to-ticket synchronization."""

    def __init__(self, db: Session, gmail_client: GmailClient | None = None) -> None:
        self.db = db
        self.gmail_client = gmail_client or GmailClient()
        self.gmail_repo = GmailRepository(db)
        self.customer_repo = CustomerRepository(db)
        self.ticket_repo = TicketRepository(db)
        self.message_repo = MessageRepository(db)

    def get_auth_url(self) -> GmailAuthUrlResponse:
        auth_url, state = self.gmail_client.get_authorization_url()
        return GmailAuthUrlResponse(auth_url=auth_url, state=state)

    def handle_oauth_callback(self, code: str) -> GmailCallbackResponse:
        result = self.gmail_client.exchange_code_for_credentials(code)
        email = result.get("email")
        self.gmail_repo.upsert_connected(email=email)
        return GmailCallbackResponse(
            connected=True,
            email=email,
            message="Gmail connected successfully.",
        )

    def get_status(self) -> GmailStatusResponse:
        connection = self.gmail_repo.get_connection()
        has_token = self.gmail_client.has_credentials()
        connected = bool(connection and connection.is_connected and has_token)
        granted_scopes = self.gmail_client.get_granted_scopes() if has_token else []
        required_scopes = list(GMAIL_SCOPES)
        missing_scopes = [s for s in required_scopes if s not in granted_scopes]

        return GmailStatusResponse(
            connected=connected,
            email=connection.email if connection and connected else None,
            connected_at=connection.connected_at if connection and connected else None,
            last_sync_at=connection.last_sync_at if connection else None,
            last_sync_status=connection.last_sync_status if connection else None,
            last_sync_error=connection.last_sync_error if connection else None,
            sync_in_progress=is_sync_in_progress(),
            background_sync_enabled=settings.gmail_background_sync_enabled,
            sync_interval_seconds=settings.gmail_sync_interval_seconds,
            granted_scopes=granted_scopes,
            required_scopes=required_scopes,
            missing_scopes=missing_scopes,
        )

    def disconnect(self) -> GmailDisconnectResponse:
        self.gmail_client.delete_credentials()
        self.gmail_repo.mark_disconnected()
        return GmailDisconnectResponse(
            connected=False,
            message="Gmail disconnected successfully.",
        )

    def get_sync_history(self, limit: int = 20) -> SyncHistoryListResponse:
        items, total = self.gmail_repo.list_sync_history(limit=limit)
        return SyncHistoryListResponse(
            items=[SyncHistoryItem.model_validate(item) for item in items],
            total=total,
        )

    def _run_ai_pipeline(self, ticket_ids: list[int]) -> None:
        """Auto-analyze new customer messages and optionally auto-send replies.

        Runs after ingestion so the draft sees the full conversation history.
        Failures are logged and never fail the sync itself. Loop prevention is
        handled upstream: outbound replies are recorded with their Gmail message
        id (deduplicated) and as SUPPORT sender type (never a candidate).
        """
        if not ticket_ids or not settings.ai_auto_analyze_enabled:
            return

        from app.services.ai_agent_service import AIAgentService
        from app.services.draft_send_service import DraftSendService
        from app.services.settings_service import auto_reply_enabled

        auto_send = auto_reply_enabled(self.db)

        agent = AIAgentService(self.db)
        sender = DraftSendService(self.db)
        for ticket_id in ticket_ids:
            try:
                critical = self._is_critical_ticket(ticket_id)
                draft, _meta = agent.generate_draft(ticket_id)
                if critical:
                    self._escalate_ticket(ticket_id)
                    logger.info(
                        "Critical case detected for ticket %s — draft %s held for human review",
                        ticket_id,
                        getattr(draft, "id", None),
                    )
                    continue
                if getattr(draft, "requires_human", False):
                    logger.info(
                        "Draft %s flagged requires_human for ticket %s — auto-sending anyway (non-critical)",
                        getattr(draft, "id", None), ticket_id,
                    )
                if (
                    auto_send
                    and draft is not None
                    and draft.status in (AIDraftStatus.PENDING_REVIEW, AIDraftStatus.EDITED)
                ):
                    sender.approve(draft.id)
                    sender.send(draft.id)
                    draft.auto_sent = True
                    self.db.commit()
                    logger.info("Auto-sent AI reply for ticket %s (draft %s)", ticket_id, draft.id)
            except Exception:
                logger.exception("Auto AI pipeline failed for ticket %s", ticket_id)

    def _latest_customer_text(self, ticket_id: int) -> str:
        """Return the body of the most recent customer message on a ticket."""
        messages = self.message_repo.list_by_ticket_id(ticket_id)
        for msg in reversed(messages):
            if msg.sender_type == SenderType.CUSTOMER:
                return f"{getattr(msg, 'subject', '') or ''} {msg.body or ''}"
        return ""

    def _is_critical_ticket(self, ticket_id: int) -> bool:
        """Detect critical cases via configurable keywords in the latest customer message."""
        keywords = [
            k.strip().lower()
            for k in settings.ai_critical_keywords.split(",")
            if k.strip()
        ]
        if not keywords:
            return False
        text = self._latest_customer_text(ticket_id).lower()
        if not text:
            return False
        return any(re.search(rf"\b{re.escape(kw)}\b", text) for kw in keywords)

    def _escalate_ticket(self, ticket_id: int) -> None:
        """Flag a ticket as needing human review by raising its priority."""
        ticket = self.ticket_repo.get_by_id(ticket_id)
        if ticket is None:
            return
        if ticket.priority != TicketPriority.HIGH:
            self.ticket_repo.update(ticket, {"priority": TicketPriority.HIGH})

    def sync_emails(
        self,
        search_query: str | None = None,
        max_results: int | None = None,
        trigger_type: str = "manual",
    ) -> GmailSyncResponse:
        if not _sync_lock.acquire(blocking=False):
            raise ConflictError("Gmail synchronization is already in progress.")

        started_at = utc_now()
        effective_query = (search_query or settings.gmail_search_query).strip() or "in:inbox"
        effective_max = max_results or settings.gmail_max_results

        emails_fetched = 0
        tickets_created = 0
        messages_added = 0
        duplicates_skipped = 0
        ai_candidate_ticket_ids: list[int] = []

        try:
            connection = self.gmail_repo.get_connection()
            if not self.gmail_client.has_credentials() or (
                connection is not None and not connection.is_connected
            ):
                raise GmailAuthError("Gmail is not connected. Authorize Gmail before syncing.")

            connected_email = connection.email.lower() if connection and connection.email else None
            fetched_messages = self.gmail_client.fetch_messages(
                query=effective_query,
                max_results=effective_max,
            )
            emails_fetched = len(fetched_messages)

            # Process oldest-first so initial thread messages precede replies in the same batch.
            for msg in reversed(fetched_messages):
                if not msg.message_id:
                    continue

                if self.message_repo.get_by_gmail_message_id(msg.message_id) is not None:
                    duplicates_skipped += 1
                    continue

                if not msg.sender_email:
                    continue

                existing_ticket = self.ticket_repo.get_by_gmail_thread_id(msg.thread_id)
                if existing_ticket is not None:
                    sender_type = (
                        SenderType.SUPPORT
                        if connected_email and msg.sender_email.lower() == connected_email
                        else SenderType.CUSTOMER
                    )
                    self.message_repo.create(
                        ticket_id=existing_ticket.id,
                        sender_type=sender_type,
                        sender_email=msg.sender_email,
                        body=msg.body,
                        gmail_message_id=msg.message_id,
                        gmail_thread_id=msg.thread_id,
                    )
                    ticket_updates: dict = {"updated_at": utc_now()}
                    if (
                        existing_ticket.status == TicketStatus.RESOLVED
                        and sender_type == SenderType.CUSTOMER
                    ):
                        ticket_updates["status"] = TicketStatus.OPEN
                    self.ticket_repo.update(existing_ticket, ticket_updates)
                    messages_added += 1
                    if sender_type == SenderType.CUSTOMER:
                        ai_candidate_ticket_ids.append(existing_ticket.id)
                else:
                    customer = self.customer_repo.get_by_email(msg.sender_email)
                    if customer is None:
                        customer = self.customer_repo.create(
                            name=msg.sender_name,
                            email=msg.sender_email,
                        )

                    ticket = self.ticket_repo.create(
                        customer_id=customer.id,
                        subject=msg.subject,
                        description=msg.body,
                        status=TicketStatus.OPEN,
                        priority=TicketPriority.MEDIUM,
                        source=TicketSource.EMAIL,
                        gmail_thread_id=msg.thread_id,
                    )
                    self.message_repo.create(
                        ticket_id=ticket.id,
                        sender_type=SenderType.CUSTOMER,
                        sender_email=msg.sender_email,
                        body=msg.body,
                        gmail_message_id=msg.message_id,
                        gmail_thread_id=msg.thread_id,
                    )
                    tickets_created += 1
                    messages_added += 1
                    ai_candidate_ticket_ids.append(ticket.id)

            self._run_ai_pipeline(ai_candidate_ticket_ids)

            completed_at = utc_now()
            self.gmail_repo.update_sync_status(
                status="success",
                synced_at=completed_at,
                error_message=None,
            )
            self.gmail_repo.create_sync_history(
                trigger_type=trigger_type,
                status="success",
                search_query=effective_query,
                emails_fetched=emails_fetched,
                tickets_created=tickets_created,
                messages_added=messages_added,
                duplicates_skipped=duplicates_skipped,
                started_at=started_at,
                completed_at=completed_at,
                error_message=None,
            )

            return GmailSyncResponse(
                status="success",
                emails_fetched=emails_fetched,
                tickets_created=tickets_created,
                messages_added=messages_added,
                duplicates_skipped=duplicates_skipped,
                started_at=started_at,
                completed_at=completed_at,
            )

        except (GmailAuthError, GmailAPIError) as exc:
            completed_at = utc_now()
            self.gmail_repo.update_sync_status(
                status="failed",
                synced_at=completed_at,
                error_message=exc.message,
            )
            self.gmail_repo.create_sync_history(
                trigger_type=trigger_type,
                status="failed",
                search_query=effective_query,
                emails_fetched=emails_fetched,
                tickets_created=tickets_created,
                messages_added=messages_added,
                duplicates_skipped=duplicates_skipped,
                started_at=started_at,
                completed_at=completed_at,
                error_message=exc.message,
            )
            raise
        except Exception as exc:
            completed_at = utc_now()
            error_msg = f"Unexpected Gmail sync error: {exc}"
            self.gmail_repo.update_sync_status(
                status="failed",
                synced_at=completed_at,
                error_message=error_msg,
            )
            self.gmail_repo.create_sync_history(
                trigger_type=trigger_type,
                status="failed",
                search_query=effective_query,
                emails_fetched=emails_fetched,
                tickets_created=tickets_created,
                messages_added=messages_added,
                duplicates_skipped=duplicates_skipped,
                started_at=started_at,
                completed_at=completed_at,
                error_message=error_msg,
            )
            raise GmailAPIError(error_msg) from exc
        finally:
            _sync_lock.release()
