from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import KnowledgeDocument, KnowledgeDocumentStatus, utc_now


class KnowledgeRepository:
    """Data access layer for knowledge-base documents."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        filename: str,
        file_type: str,
        file_size: int,
        stored_filename: str,
    ) -> KnowledgeDocument:
        document = KnowledgeDocument(
            filename=filename,
            file_type=file_type,
            file_size=file_size,
            stored_filename=stored_filename,
        )
        self.db.add(document)
        self.db.commit()
        self.db.refresh(document)
        return document

    def get(self, document_id: int) -> KnowledgeDocument | None:
        return self.db.get(KnowledgeDocument, document_id)

    def list_documents(self, limit: int = 100) -> tuple[list[KnowledgeDocument], int]:
        total = self.db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0
        stmt = (
            select(KnowledgeDocument)
            .order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id.desc())
            .limit(limit)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total

    def update_status(
        self,
        document: KnowledgeDocument,
        status: KnowledgeDocumentStatus,
        error_message: str | None = None,
        chunk_count: int | None = None,
    ) -> KnowledgeDocument:
        document.status = status
        document.error_message = error_message
        if chunk_count is not None:
            document.chunk_count = chunk_count
        document.updated_at = utc_now()
        self.db.commit()
        self.db.refresh(document)
        return document

    def delete(self, document: KnowledgeDocument) -> None:
        self.db.delete(document)
        self.db.commit()
