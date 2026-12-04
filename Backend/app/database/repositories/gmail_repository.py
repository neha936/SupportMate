from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import GmailConnection, SyncHistory, utc_now


class GmailRepository:
    """Data access layer for Gmail connection state and sync history."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_connection(self) -> GmailConnection | None:
        stmt = select(GmailConnection).order_by(GmailConnection.id.asc())
        return self.db.scalar(stmt)

    def upsert_connected(self, email: str | None) -> GmailConnection:
        connection = self.get_connection()
        now = utc_now()
        if connection is None:
            connection = GmailConnection(
                email=email,
                is_connected=True,
                connected_at=now,
                disconnected_at=None,
            )
            self.db.add(connection)
        else:
            connection.email = email
            connection.is_connected = True
            connection.connected_at = now
            connection.disconnected_at = None
        self.db.commit()
        self.db.refresh(connection)
        return connection

    def mark_disconnected(self) -> GmailConnection | None:
        connection = self.get_connection()
        if connection is None:
            return None
        connection.is_connected = False
        connection.disconnected_at = utc_now()
        self.db.commit()
        self.db.refresh(connection)
        return connection

    def update_sync_status(
        self,
        status: str,
        synced_at: datetime,
        error_message: str | None = None,
    ) -> GmailConnection | None:
        connection = self.get_connection()
        if connection is None:
            return None
        connection.last_sync_at = synced_at
        connection.last_sync_status = status
        connection.last_sync_error = error_message
        self.db.commit()
        self.db.refresh(connection)
        return connection

    def create_sync_history(
        self,
        trigger_type: str,
        status: str,
        search_query: str | None,
        emails_fetched: int,
        tickets_created: int,
        messages_added: int,
        duplicates_skipped: int,
        started_at: datetime,
        completed_at: datetime,
        error_message: str | None = None,
    ) -> SyncHistory:
        record = SyncHistory(
            trigger_type=trigger_type,
            status=status,
            search_query=search_query,
            emails_fetched=emails_fetched,
            tickets_created=tickets_created,
            messages_added=messages_added,
            duplicates_skipped=duplicates_skipped,
            started_at=started_at,
            completed_at=completed_at,
            error_message=error_message,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def list_sync_history(self, limit: int = 20) -> tuple[list[SyncHistory], int]:
        total = self.db.scalar(select(func.count()).select_from(SyncHistory)) or 0
        stmt = (
            select(SyncHistory)
            .order_by(SyncHistory.started_at.desc(), SyncHistory.id.desc())
            .limit(limit)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total
