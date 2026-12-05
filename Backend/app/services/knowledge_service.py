import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import BackgroundTasks, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import NotFoundError, ValidationError
from app.database.models import KnowledgeDocument, KnowledgeDocumentStatus
from app.database.repositories.knowledge_repository import KnowledgeRepository
from app.integrations.embeddings import EmbeddingError, EmbeddingService
from app.integrations.vector_store import VectorStore
from app.schemas.knowledge_schema import (
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
    RetrieveResponse,
    RetrievedChunk,
)
from app.services.document_parsers import DocumentProcessingError, extract_document_text
from app.services.text_splitter import split_segments_into_chunks

if TYPE_CHECKING:
    pass


class KnowledgeService:
    """Orchestrates knowledge-document upload, processing, retrieval, and deletion."""

    ALLOWED_EXTENSIONS = {
        ".pdf": "pdf",
        ".txt": "txt",
        ".docx": "docx",
    }

    def __init__(
        self,
        db: Session,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self.db = db
        self.repo = KnowledgeRepository(db)
        self.embeddings = embedding_service or EmbeddingService()
        self.vector_store = vector_store or VectorStore()

    def _sync_collection_for_backend(self) -> None:
        """Keep the ChromaDB collection aligned with the active embedding
        backend so vector dimensions never mix (3072-dim Gemini vs 768-dim local)."""
        expected = (VectorStore.LOCAL_COLLECTION_NAME
                    if getattr(self.embeddings, "backend", "gemini") == "local"
                    else VectorStore.COLLECTION_NAME)
        if getattr(self.vector_store, "collection_name", expected) != expected:
            self.vector_store.collection_name = expected
            if hasattr(self.vector_store, "_collection"):
                self.vector_store._collection = None  # force re-resolve

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------
    def validate_upload(self, filename: str, size_bytes: int) -> str:
        suffix = Path(filename).suffix.lower()
        file_type = self.ALLOWED_EXTENSIONS.get(suffix)
        if file_type is None:
            raise ValidationError(
                "Unsupported file type "
                f"'{suffix or 'unknown'}'. Supported types: PDF, TXT, DOCX."
            )
        if size_bytes <= 0:
            raise ValidationError("The uploaded file is empty.")
        max_bytes = settings.max_upload_size_mb * 1024 * 1024
        if size_bytes > max_bytes:
            raise ValidationError(
                f"File size exceeds the maximum allowed size of "
                f"{settings.max_upload_size_mb} MB."
            )
        return file_type

    def upload_document(
        self, file: UploadFile, background_tasks: BackgroundTasks
    ) -> KnowledgeDocument:
        filename = (file.filename or "").strip()
        if not filename:
            raise ValidationError("A filename is required.")
        content = file.file.read()
        file_type = self.validate_upload(filename, len(content))

        upload_dir = Path(settings.knowledge_base_upload_directory)
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored_filename = f"{uuid.uuid4().hex}{Path(filename).suffix.lower()}"
        (upload_dir / stored_filename).write_bytes(content)

        document = self.repo.create(
            filename=filename,
            file_type=file_type,
            file_size=len(content),
            stored_filename=stored_filename,
        )
        background_tasks.add_task(process_document_task, document.id)
        return document

    # ------------------------------------------------------------------
    # Listing / detail / reprocess / delete
    # ------------------------------------------------------------------
    def list_documents(self) -> KnowledgeDocumentListResponse:
        items, total = self.repo.list_documents()
        return KnowledgeDocumentListResponse(
            items=[KnowledgeDocumentResponse.model_validate(item) for item in items],
            total=total,
        )

    def get_document(self, document_id: int) -> KnowledgeDocument:
        document = self.repo.get(document_id)
        if document is None:
            raise NotFoundError("Knowledge document not found.")
        return document

    def reprocess_document(
        self, document_id: int, background_tasks: BackgroundTasks
    ) -> KnowledgeDocument:
        document = self.get_document(document_id)
        stored_path = self._stored_path(document)
        if not stored_path.is_file():
            raise NotFoundError("The stored file for this document no longer exists.")
        self.repo.update_status(
            document, KnowledgeDocumentStatus.PENDING, error_message=None, chunk_count=0
        )
        background_tasks.add_task(process_document_task, document.id)
        return document

    def delete_document(self, document_id: int) -> None:
        document = self.get_document(document_id)
        self.vector_store.delete_by_document(document_id)
        stored_path = self._stored_path(document)
        if stored_path.is_file():
            stored_path.unlink()
        self.repo.delete(document)

    # ------------------------------------------------------------------
    # Processing pipeline
    # ------------------------------------------------------------------
    def process_document(self, document_id: int) -> None:
        """Extract, chunk, embed, and store a document. Safe to call from a
        background task with a dedicated DB session."""
        document = self.repo.get(document_id)
        if document is None:
            return
        try:
            self.repo.update_status(document, KnowledgeDocumentStatus.PROCESSING)
            stored_path = self._stored_path(document)
            segments = extract_document_text(stored_path, document.file_type)
            if not segments:
                raise DocumentProcessingError(
                    "No extractable text was found in the document."
                )
            chunks = split_segments_into_chunks(
                segments,
                chunk_size=settings.rag_chunk_size,
                chunk_overlap=settings.rag_chunk_overlap,
            )
            if not chunks:
                raise DocumentProcessingError(
                    "The document could not be split into chunks."
                )
            self._sync_collection_for_backend()
            embeddings = self.embeddings.embed_texts([chunk.text for chunk in chunks])
            self._sync_collection_for_backend()  # backend may have flipped to local
            self.vector_store.delete_by_document(document.id)
            self.vector_store.upsert_chunks(
                document.id,
                document.filename,
                [
                    {
                        "id": f"{document.id}:{chunk.chunk_index}",
                        "embedding": embedding,
                        "text": chunk.text,
                        "page_number": chunk.page_number,
                        "chunk_index": chunk.chunk_index,
                    }
                    for chunk, embedding in zip(chunks, embeddings)
                ],
            )
            self.repo.update_status(
                document,
                KnowledgeDocumentStatus.COMPLETED,
                chunk_count=len(chunks),
            )
        except Exception as exc:
            self.repo.update_status(
                document, KnowledgeDocumentStatus.FAILED, error_message=str(exc)
            )
            try:
                self.vector_store.delete_by_document(document.id)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def retrieve(
        self,
        question: str,
        top_k: int | None = None,
        document_id: int | None = None,
    ) -> RetrieveResponse:
        question = (question or "").strip()
        if not question:
            raise ValidationError("Question is required.")
        if document_id is not None:
            self.get_document(document_id)
        effective_top_k = top_k or settings.rag_top_k
        self._sync_collection_for_backend()
        query_embedding = self.embeddings.embed_query(question)
        self._sync_collection_for_backend()  # backend may have flipped to local
        raw_results = self.vector_store.query(
            query_embedding,
            top_k=effective_top_k,
            document_id=document_id,
        )
        min_score = settings.rag_min_relevance_score
        results = [
            RetrievedChunk(
                chunk_id=result["chunk_id"],
                document_id=result["document_id"],
                filename=result["filename"],
                page_number=result["page_number"],
                chunk_index=result["chunk_index"],
                text=result["text"],
                score=result["score"],
            )
            for result in raw_results
            if result["score"] >= min_score
        ]
        if not results:
            return RetrieveResponse(
                results=[],
                message="No relevant information found in the knowledge base.",
            )
        return RetrieveResponse(
            results=results,
            message=f"Found {len(results)} relevant chunk(s).",
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _stored_path(document: KnowledgeDocument) -> Path:
        upload_dir = Path(settings.knowledge_base_upload_directory)
        return upload_dir / document.stored_filename


def process_document_task(document_id: int) -> None:
    """Background task entry point: process a document in a fresh DB session."""
    from app.database.database import SessionLocal

    db = SessionLocal()
    try:
        KnowledgeService(db).process_document(document_id)
    finally:
        db.close()


def get_stored_file_path(document: KnowledgeDocument) -> Path:
    return KnowledgeService._stored_path(document)
