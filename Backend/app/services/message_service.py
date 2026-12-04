from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationError
from app.database.models import Message, SenderType, utc_now
from app.database.repositories.message_repository import MessageRepository
from app.database.repositories.ticket_repository import TicketRepository
from app.integrations.gmail_client import GmailClient
from app.schemas.message_schema import MessageCreate


class MessageService:
    """Business logic for ticket messages."""

    def __init__(self, db: Session, gmail_client: GmailClient | None = None) -> None:
        self.message_repo = MessageRepository(db)
        self.ticket_repo = TicketRepository(db)
        self.db = db
        self.gmail = gmail_client or GmailClient()

    def add_message(self, ticket_id: int, data: MessageCreate) -> Message:
        ticket = self.ticket_repo.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket with id {ticket_id} not found.")

        sender_email = str(data.sender_email).lower() if data.sender_email else None
        return self.message_repo.create(
            ticket_id=ticket_id,
            sender_type=data.sender_type,
            sender_email=sender_email,
            body=data.body.strip(),
        )

    def send_reply(self, ticket_id: int, body: str) -> Message:
        """Send a manual reply to the customer via Gmail and record it."""
        ticket = self.ticket_repo.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket with id {ticket_id} not found.")
        body = (body or "").strip()
        if not body:
            raise ValidationError("Reply body cannot be empty.")
        to_email = ticket.customer.email if ticket.customer else None
        if not ticket.gmail_thread_id:
            raise ValidationError(
                "This ticket has no Gmail thread. Replies can only be sent for "
                "tickets synced from Gmail."
            )
        if not to_email or "@" not in to_email:
            raise ValidationError("No valid recipient email for this ticket.")

        in_reply_to = None
        for message in reversed(ticket.messages):
            if message.sender_type == SenderType.CUSTOMER and message.gmail_message_id:
                in_reply_to = message.gmail_message_id
                break

        sent = self.gmail.send_reply(
            to_email=to_email,
            subject=ticket.subject,
            body_text=body,
            thread_id=ticket.gmail_thread_id,
            in_reply_to=in_reply_to,
            references=in_reply_to,
        )

        sent_message_id = sent.get("id") or ""
        existing = None
        if sent_message_id:
            existing = next(
                (m for m in ticket.messages if m.gmail_message_id == sent_message_id),
                None,
            )
        if existing is not None:
            return existing
        message = self.message_repo.create(
            ticket_id=ticket_id,
            sender_type=SenderType.SUPPORT,
            body=body,
            gmail_message_id=sent_message_id or None,
            gmail_thread_id=sent.get("threadId") or ticket.gmail_thread_id,
        )
        self.ticket_repo.update(ticket, {"updated_at": utc_now()})
        return message

    def list_messages(self, ticket_id: int) -> list[Message]:
        ticket = self.ticket_repo.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket with id {ticket_id} not found.")
        return self.message_repo.list_by_ticket_id(ticket_id)
