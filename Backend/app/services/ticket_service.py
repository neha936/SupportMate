from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.database.models import (
    AIDraft,
    AIDraftStatus,
    Customer,
    Message,
    SenderType,
    Ticket,
    TicketStatus,
)
from app.database.repositories.customer_repository import CustomerRepository
from app.database.repositories.ticket_repository import TicketRepository
from app.schemas.ticket_schema import (
    AnalyticsVolumePoint,
    DashboardAnalyticsResponse,
    DashboardStatsResponse,
    TicketCreate,
    TicketListResponse,
    TicketUpdate,
)


class TicketService:
    """Business logic for managing support tickets and dashboard metrics."""

    def __init__(self, db: Session) -> None:
        self.ticket_repo = TicketRepository(db)
        self.customer_repo = CustomerRepository(db)

    def create_ticket(self, data: TicketCreate) -> Ticket:
        customer = self.customer_repo.get_by_id(data.customer_id)
        if customer is None:
            raise NotFoundError(f"Customer with id {data.customer_id} not found.")

        return self.ticket_repo.create(
            customer_id=data.customer_id,
            subject=data.subject.strip(),
            description=data.description.strip(),
            status=data.status,
            priority=data.priority,
            source=data.source,
            gmail_thread_id=data.gmail_thread_id,
        )

    @staticmethod
    def _attention_data(
        db: Session, ticket_ids: list[int] | set[int]
    ) -> tuple[dict[int, str], set[int]]:
        """Latest message sender per ticket + tickets with held AI drafts."""
        latest_sender: dict[int, str] = {}
        review_ids: set[int] = set()
        if not ticket_ids:
            return latest_sender, review_ids
        ids = list(ticket_ids)
        for msg in db.scalars(
            select(Message)
            .where(Message.ticket_id.in_(ids))
            .order_by(Message.created_at.asc(), Message.id.asc())
        ).all():
            st = msg.sender_type.value if hasattr(msg.sender_type, "value") else str(msg.sender_type)
            latest_sender[msg.ticket_id] = st
        review_ids = {
            row[0]
            for row in db.execute(
                select(AIDraft.ticket_id).where(
                    AIDraft.ticket_id.in_(ids),
                    AIDraft.status.in_([AIDraftStatus.PENDING_REVIEW, AIDraftStatus.EDITED]),
                )
            ).all()
        }
        return latest_sender, review_ids

    @staticmethod
    def _status_bucket(
        ticket: Ticket, latest_sender: dict[int, str], review_ids: set[int]
    ) -> str:
        """Single source of truth for dashboard bucketing.

        resolved -> RESOLVED status only.
        pending  -> PENDING status, awaiting customer response (latest message
                    from customer), or an AI draft held for review.
        open     -> everything else.
        """
        if ticket.status == TicketStatus.RESOLVED:
            return "resolved"
        if (
            ticket.status == TicketStatus.PENDING
            or latest_sender.get(ticket.id) == SenderType.CUSTOMER.value
            or ticket.id in review_ids
        ):
            return "pending"
        return "open"

    def list_tickets(
        self,
        skip: int = 0,
        limit: int = 20,
        status: TicketStatus | None = None,
    ) -> TicketListResponse:
        items, total = self.ticket_repo.list(skip=skip, limit=limit, status=status)
        latest_sender, review_ids = self._attention_data(
            self.ticket_repo.db, [t.id for t in items]
        )
        for ticket in items:
            ticket.awaiting_response = (
                latest_sender.get(ticket.id) == SenderType.CUSTOMER.value
            )
            ticket.pending_review = ticket.id in review_ids
        return TicketListResponse(items=items, total=total, skip=skip, limit=limit)

    def get_ticket_details(self, ticket_id: int) -> Ticket:
        ticket = self.ticket_repo.get_by_id_with_details(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket with id {ticket_id} not found.")
        return ticket

    def update_ticket(self, ticket_id: int, data: TicketUpdate) -> Ticket:
        ticket = self.ticket_repo.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket with id {ticket_id} not found.")

        updates = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
        if not updates:
            return ticket

        return self.ticket_repo.update(ticket, updates)

    def delete_ticket(self, ticket_id: int) -> None:
        ticket = self.ticket_repo.get_by_id(ticket_id)
        if ticket is None:
            raise NotFoundError(f"Ticket with id {ticket_id} not found.")
        self.ticket_repo.delete(ticket)

    def get_dashboard_stats(self) -> DashboardStatsResponse:
        tickets, _total = self.ticket_repo.list(skip=0, limit=10000)
        latest_sender, review_ids = self._attention_data(
            self.ticket_repo.db, [t.id for t in tickets]
        )

        open_tickets = pending_tickets = resolved_tickets = 0
        for ticket in tickets:
            bucket = self._status_bucket(ticket, latest_sender, review_ids)
            if bucket == "resolved":
                resolved_tickets += 1
            elif bucket == "pending":
                pending_tickets += 1
            else:
                open_tickets += 1
        total_tickets = open_tickets + pending_tickets + resolved_tickets
        total_customers = self.customer_repo.count_all()

        return DashboardStatsResponse(
            total_tickets=total_tickets,
            open_tickets=open_tickets,
            pending_tickets=pending_tickets,
            resolved_tickets=resolved_tickets,
            total_customers=total_customers,
        )

    def get_dashboard_analytics(self) -> DashboardAnalyticsResponse:
        """Aggregated metrics for dashboard charts: volume, status, priority."""
        db = self.ticket_repo.db
        now = datetime.now(timezone.utc)
        start_14d = now - timedelta(days=14)
        start_28d = now - timedelta(days=28)

        # Daily ticket volume for the last 14 days (UTC days)
        rows = db.execute(
            select(func.date(Ticket.created_at), func.count(Ticket.id))
            .where(Ticket.created_at >= start_14d)
            .group_by(func.date(Ticket.created_at))
        ).all()
        counts = {str(day): count for day, count in rows}
        volume: list[AnalyticsVolumePoint] = []
        for i in range(13, -1, -1):
            day = (now - timedelta(days=i)).date().isoformat()
            volume.append(AnalyticsVolumePoint(date=day, count=counts.get(day, 0)))

        tickets_14d = db.scalar(
            select(func.count(Ticket.id)).where(Ticket.created_at >= start_14d)
        ) or 0
        tickets_prev = db.scalar(
            select(func.count(Ticket.id)).where(
                Ticket.created_at >= start_28d, Ticket.created_at < start_14d
            )
        ) or 0

        # Status distribution uses the same derived buckets as dashboard stats
        all_tickets, _ = self.ticket_repo.list(skip=0, limit=10000)
        latest_sender, review_ids = self._attention_data(
            db, [t.id for t in all_tickets]
        )
        status_dist = {"open": 0, "pending": 0, "resolved": 0}
        for t in all_tickets:
            status_dist[self._status_bucket(t, latest_sender, review_ids)] += 1

        priority_rows = db.execute(
            select(Ticket.priority, func.count(Ticket.id)).group_by(Ticket.priority)
        ).all()
        priority_dist = {
            (p.value if hasattr(p, "value") else str(p)): c for p, c in priority_rows
        }

        customers_14d = db.scalar(
            select(func.count(Customer.id)).where(Customer.created_at >= start_14d)
        ) or 0
        customers_prev = db.scalar(
            select(func.count(Customer.id)).where(
                Customer.created_at >= start_28d, Customer.created_at < start_14d
            )
        ) or 0

        return DashboardAnalyticsResponse(
            volume_14d=volume,
            tickets_last_14d=tickets_14d,
            tickets_prev_14d=tickets_prev,
            status_distribution=status_dist,
            priority_distribution=priority_dist,
            new_customers_14d=customers_14d,
            new_customers_prev_14d=customers_prev,
        )
