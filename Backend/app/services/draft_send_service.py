from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, NotFoundError, ValidationError
from app.database.models import (
    AIDraft,
    AIDraftStatus,
    Message,
    SenderType,
    Ticket,
    utc_now,
)
from app.database.repositories.ai_draft_repository import AIDraftRepository
from app.integrations.gmail_client import GmailClient

SENDABLE_STATUSES = {AIDraftStatus.APPROVED, AIDraftStatus.FAILED}
TERMINAL_STATUSES = {AIDraftStatus.SENT, AIDraftStatus.REJECTED, AIDraftStatus.SENDING}


class SendError(AppException):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message=message, status_code=status_code)


class DraftSendService:
    """Human-approval send workflow. Sending only happens via explicit API call."""

    def __init__(self, db: Session, gmail_client: GmailClient | None = None) -> None:
        self.db = db
        self.repo = AIDraftRepository(db)
        self.gmail = gmail_client or GmailClient()

    # ------------------------------------------------------------------
    # Review actions
    # ------------------------------------------------------------------
    def approve(self, draft_id: int) -> AIDraft:
        draft = self.repo.get(draft_id)
        if draft is None:
            raise NotFoundError("Draft not found.")
        if draft.status in TERMINAL_STATUSES:
            raise ValidationError(
                f"Cannot approve a draft in status '{draft.status.value}'."
            )
        if not (draft.reply_text or "").strip():
            raise ValidationError("Cannot approve an empty draft.")
        draft.status = AIDraftStatus.APPROVED
        draft.approved_at = utc_now()
        draft.send_error = None
        self.db.commit()
        self.db.refresh(draft)
        return draft

    def reject(self, draft_id: int, reason: str | None = None) -> AIDraft:
        draft = self.repo.get(draft_id)
        if draft is None:
            raise NotFoundError("Draft not found.")
        if draft.status in {AIDraftStatus.SENT, AIDraftStatus.SENDING}:
            raise ValidationError(
                f"Cannot reject a draft in status '{draft.status.value}'."
            )
        draft.status = AIDraftStatus.REJECTED
        draft.rejected_at = utc_now()
        draft.rejection_reason = reason
        self.db.commit()
        self.db.refresh(draft)
        return draft

    # ------------------------------------------------------------------
    # Send
    # ------------------------------------------------------------------
    def send(self, draft_id: int) -> tuple[AIDraft, dict]:
        draft = self.repo.get(draft_id)
        if draft is None:
            raise NotFoundError("Draft not found.")
        if draft.status == AIDraftStatus.SENT:
            raise ValidationError("This draft has already been sent.")
        if draft.status == AIDraftStatus.REJECTED:
            raise ValidationError("Rejected drafts cannot be sent.")
        if draft.status == AIDraftStatus.SENDING:
            raise ValidationError("This draft is already being sent.")
        if draft.status not in SENDABLE_STATUSES:
            raise ValidationError(
                "Draft must be approved before sending "
                f"(current status: '{draft.status.value}')."
            )
        if not (draft.reply_text or "").strip():
            raise ValidationError("Cannot send an empty draft.")

        ticket = self.db.get(Ticket, draft.ticket_id)
        if ticket is None:
            raise NotFoundError("Ticket not found.")
        to_email = ticket.customer.email if ticket.customer else None
        if not ticket.gmail_thread_id:
            raise ValidationError(
                "This ticket has no Gmail thread. Replies can only be sent for "
                "tickets synced from Gmail."
            )
        if not to_email or "@" not in to_email:
            raise ValidationError("No valid recipient email for this ticket.")

        # Atomically claim the draft for sending (duplicate-send protection).
        claimed = self.db.execute(
            update(AIDraft)
            .where(
                AIDraft.id == draft_id,
                AIDraft.status.in_(list(SENDABLE_STATUSES)),
            )
            .values(status=AIDraftStatus.SENDING, updated_at=utc_now())
        )
        self.db.commit()
        if claimed.rowcount != 1:
            raise ValidationError("This draft is already being sent or was sent.")
        self.db.refresh(draft)

        # Threading headers from the most recent customer Gmail message.
        in_reply_to = None
        for message in reversed(ticket.messages):
            if message.sender_type == SenderType.CUSTOMER and message.gmail_message_id:
                in_reply_to = message.gmail_message_id
                break

        try:
            sent = self.gmail.send_reply(
                to_email=to_email,
                subject=ticket.subject,
                body_text=draft.reply_text,
                thread_id=ticket.gmail_thread_id,
                in_reply_to=in_reply_to,
                references=in_reply_to,
            )
        except Exception as exc:
            draft.status = AIDraftStatus.FAILED
            draft.send_error = f"Send failed: {exc}"[:500]
            self.db.commit()
            self.db.refresh(draft)
            raise SendError(f"Failed to send reply via Gmail: {exc}") from exc

        sent_message_id = sent.get("id") or ""
        sent_thread_id = sent.get("threadId") or ticket.gmail_thread_id

        # Record the sent reply in the ticket conversation (deduplicated by
        # the unique gmail_message_id constraint).
        existing = None
        if sent_message_id:
            existing = next(
                (m for m in ticket.messages if m.gmail_message_id == sent_message_id),
                None,
            )
        if existing is None:
            self.db.add(
                Message(
                    ticket_id=ticket.id,
                    sender_type=SenderType.SUPPORT,
                    body=draft.reply_text,
                    gmail_message_id=sent_message_id or None,
                    gmail_thread_id=sent_thread_id,
                )
            )

        draft.status = AIDraftStatus.SENT
        draft.sent_at = utc_now()
        draft.sent_gmail_message_id = sent_message_id or None
        draft.send_error = None
        self.db.commit()
        self.db.refresh(draft)

        return draft, {
            "gmail_message_id": sent_message_id,
            "gmail_thread_id": sent_thread_id,
            "recipient": to_email,
        }
