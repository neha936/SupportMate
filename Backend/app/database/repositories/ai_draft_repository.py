import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import AIDraft, AIDraftStatus


class AIDraftRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, **fields) -> AIDraft:
        draft = AIDraft(**fields)
        self.db.add(draft)
        self.db.commit()
        self.db.refresh(draft)
        return draft

    def get(self, draft_id: int) -> AIDraft | None:
        return self.db.get(AIDraft, draft_id)

    def list_for_ticket(self, ticket_id: int) -> list[AIDraft]:
        return list(self.db.scalars(
            select(AIDraft).where(AIDraft.ticket_id == ticket_id)
            .order_by(AIDraft.created_at.desc())
        ).all())

    def list_recent(self, limit: int = 50) -> list[AIDraft]:
        return list(self.db.scalars(
            select(AIDraft).order_by(AIDraft.created_at.desc()).limit(limit)
        ).all())

    def list_pending_review(self) -> list[AIDraft]:
        return list(self.db.scalars(
            select(AIDraft)
            .where(AIDraft.status.in_([AIDraftStatus.PENDING_REVIEW, AIDraftStatus.EDITED]))
            .order_by(AIDraft.created_at.desc())
        ).all())

    def update(self, draft: AIDraft, reply_text: str | None = None,
               status: AIDraftStatus | None = None) -> AIDraft:
        if reply_text is not None:
            draft.reply_text = reply_text
            draft.status = AIDraftStatus.EDITED
        if status is not None:
            draft.status = status
        self.db.commit()
        self.db.refresh(draft)
        return draft
