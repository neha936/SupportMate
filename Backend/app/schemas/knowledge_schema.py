from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.database.models import KnowledgeDocumentStatus


class KnowledgeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    file_type: str
    file_size: int
    status: KnowledgeDocumentStatus
    error_message: str | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentListResponse(BaseModel):
    items: list[KnowledgeDocumentResponse]
    total: int


class RetrieveRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    document_id: int | None = None


class RetrievedChunk(BaseModel):
    chunk_id: str
    document_id: int
    filename: str
    page_number: int | None
    chunk_index: int
    text: str
    score: float


class RetrieveResponse(BaseModel):
    results: list[RetrievedChunk]
    message: str
