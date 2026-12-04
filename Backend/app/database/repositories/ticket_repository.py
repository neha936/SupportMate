from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database.models import Ticket, TicketPriority, TicketSource, TicketStatus


class TicketRepository:
    """Data access layer for Ticket records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        customer_id: int,
        subject: str,
        description: str,
        status: TicketStatus,
        priority: TicketPriority,
        source: TicketSource,
        gmail_thread_id: str | None = None,
    ) -> Ticket:
        ticket = Ticket(
            customer_id=customer_id,
            subject=subject,
            description=description,
            status=status,
            priority=priority,
            source=source,
            gmail_thread_id=gmail_thread_id,
        )
        self.db.add(ticket)
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def get_by_id(self, ticket_id: int) -> Ticket | None:
        return self.db.get(Ticket, ticket_id)

    def get_by_gmail_thread_id(self, gmail_thread_id: str) -> Ticket | None:
        stmt = (
            select(Ticket)
            .where(Ticket.gmail_thread_id == gmail_thread_id)
            .order_by(Ticket.id.asc())
        )
        return self.db.scalar(stmt)

    def get_by_id_with_details(self, ticket_id: int) -> Ticket | None:
        stmt = (
            select(Ticket)
            .options(selectinload(Ticket.customer), selectinload(Ticket.messages))
            .where(Ticket.id == ticket_id)
        )
        return self.db.scalar(stmt)

    def list(
        self,
        skip: int = 0,
        limit: int = 20,
        status: TicketStatus | None = None,
    ) -> tuple[list[Ticket], int]:
        count_stmt = select(func.count()).select_from(Ticket)
        items_stmt = select(Ticket).order_by(Ticket.created_at.desc(), Ticket.id.desc())

        if status is not None:
            count_stmt = count_stmt.where(Ticket.status == status)
            items_stmt = items_stmt.where(Ticket.status == status)

        total = self.db.scalar(count_stmt) or 0
        items = list(self.db.scalars(items_stmt.offset(skip).limit(limit)).all())
        return items, total

    def update(self, ticket: Ticket, updates: dict) -> Ticket:
        for field, value in updates.items():
            setattr(ticket, field, value)
        self.db.commit()
        self.db.refresh(ticket)
        return ticket

    def delete(self, ticket: Ticket) -> None:
        self.db.delete(ticket)
        self.db.commit()

    def count_by_status(self) -> dict[str, int]:
        stmt = select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
        rows = self.db.execute(stmt).all()
        counts = {
            TicketStatus.OPEN.value: 0,
            TicketStatus.PENDING.value: 0,
            TicketStatus.RESOLVED.value: 0,
        }
        for ticket_status, count in rows:
            key = ticket_status.value if isinstance(ticket_status, TicketStatus) else str(ticket_status)
            counts[key] = count
        return counts
