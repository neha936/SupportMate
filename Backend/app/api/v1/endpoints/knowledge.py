from fastapi import APIRouter, BackgroundTasks, Depends, Response, status
from fastapi import UploadFile

from app.dependencies import get_knowledge_service
from app.schemas.knowledge_schema import (
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
    RetrieveRequest,
    RetrieveResponse,
)
from app.services.knowledge_service import KnowledgeService

router = APIRouter(prefix="/knowledge", tags=["Knowledge Base"])


@router.post(
    "/documents",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    file: UploadFile,
    background_tasks: BackgroundTasks,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentResponse:
    return service.upload_document(file, background_tasks)


@router.get("/documents", response_model=KnowledgeDocumentListResponse)
def list_documents(
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentListResponse:
    return service.list_documents()


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentResponse)
def get_document(
    document_id: int,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentResponse:
    return service.get_document(document_id)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    service.delete_document(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/{document_id}/reprocess", response_model=KnowledgeDocumentResponse)
def reprocess_document(
    document_id: int,
    background_tasks: BackgroundTasks,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentResponse:
    return service.reprocess_document(document_id, background_tasks)


@router.post("/retrieve", response_model=RetrieveResponse)
def retrieve(
    payload: RetrieveRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
) -> RetrieveResponse:
    return service.retrieve(
        question=payload.question,
        top_k=payload.top_k,
        document_id=payload.document_id,
    )
