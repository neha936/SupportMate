from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Message, SenderType


class MessageRepository:
    """Data access layer for Message records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        ticket_id: int,
        sender_type: SenderType,
        body: str,
        sender_email: str | None = None,
        gmail_message_id: str | None = None,
        gmail_thread_id: str | None = None,
    ) -> Message:
        message = Message(
            ticket_id=ticket_id,
            sender_type=sender_type,
            sender_email=sender_email,
            body=body,
            gmail_message_id=gmail_message_id,
            gmail_thread_id=gmail_thread_id,
        )
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        return message

    def get_by_gmail_message_id(self, gmail_message_id: str) -> Message | None:
        stmt = select(Message).where(Message.gmail_message_id == gmail_message_id)
        return self.db.scalar(stmt)

    def list_by_ticket_id(self, ticket_id: int) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.ticket_id == ticket_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
        return list(self.db.scalars(stmt).all())
