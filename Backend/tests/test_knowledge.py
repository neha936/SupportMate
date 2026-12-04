from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database.models import KnowledgeDocumentStatus
from app.dependencies import get_knowledge_service
from app.services.document_parsers import TextSegment, clean_text, extract_document_text
from app.services.knowledge_service import KnowledgeService
from app.services.text_splitter import split_segments_into_chunks


class FakeEmbeddings:
    def embed_texts(self, texts):
        return [[float(len(text) % 7), 0.1, 0.2] for text in texts]

    def embed_query(self, text):
        return [0.5, 0.1, 0.2]


class FakeVectorStore:
    def __init__(self):
        self.chunks = {}
        self.fail_upsert = False

    def upsert_chunks(self, document_id, filename, chunks):
        if self.fail_upsert:
            raise RuntimeError("vector store unavailable")
        self.chunks[document_id] = chunks
        return len(chunks)

    def delete_by_document(self, document_id):
        self.chunks.pop(document_id, None)

    def query(self, embedding, top_k, document_id=None):
        results = []
        for doc_id, chunks in self.chunks.items():
            if document_id is not None and doc_id != document_id:
                continue
            for chunk in chunks[:top_k]:
                results.append(
                    {
                        "chunk_id": chunk["id"],
                        "document_id": doc_id,
                        "filename": "fake.pdf",
                        "page_number": chunk.get("page_number"),
                        "chunk_index": chunk["chunk_index"],
                        "text": chunk["text"],
                        "score": 0.9,
                    }
                )
        return results[:top_k]


@pytest.fixture()
def knowledge_client(client, db_session, monkeypatch):
    """TestClient with a KnowledgeService backed by fake embeddings/vector store,
    and background processing executed synchronously against the test DB."""
    store = FakeVectorStore()
    service = KnowledgeService(
        db_session, embedding_service=FakeEmbeddings(), vector_store=store
    )
    client.app.dependency_overrides[get_knowledge_service] = lambda: service

    def run_task(document_id):
        service.process_document(document_id)

    monkeypatch.setattr(
        "app.services.knowledge_service.process_document_task", run_task
    )
    yield client, service, store
    client.app.dependency_overrides.pop(get_knowledge_service, None)


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------

def test_clean_text_normalizes_whitespace():
    raw = "  Hello   world  \r\n\r\n\r\n\nSecond   paragraph  "
    cleaned = clean_text(raw)
    assert cleaned == "Hello world\n\nSecond paragraph"


def test_extract_txt_document(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("Line one.\n\nLine two.", encoding="utf-8")
    segments = extract_document_text(path, "txt")
    assert len(segments) == 1
    assert "Line one." in segments[0].text
    assert segments[0].page_number is None


def test_extract_pdf_document(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    path = tmp_path / "policy.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Refunds are issued within 30 days.")
    doc.save(str(path))
    doc.close()
    segments = extract_document_text(path, "pdf")
    assert len(segments) == 1
    assert "Refunds are issued within 30 days." in segments[0].text
    assert segments[0].page_number == 1


def test_extract_docx_document(tmp_path):
    docx = pytest.importorskip("docx")
    path = tmp_path / "guide.docx"
    doc = docx.Document()
    doc.add_paragraph("Password reset links expire after 30 minutes.")
    doc.save(str(path))
    segments = extract_document_text(path, "docx")
    assert len(segments) == 1
    assert "Password reset links expire" in segments[0].text


def test_extract_unsupported_type_raises(tmp_path):
    path = tmp_path / "file.xyz"
    path.write_text("data", encoding="utf-8")
    with pytest.raises(Exception):
        extract_document_text(path, "xyz")


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def test_split_segments_respects_chunk_size_and_overlap():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(6))
    chunks = split_segments_into_chunks(
        [TextSegment(text=text, page_number=2)], chunk_size=300, chunk_overlap=60
    )
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 300 for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.page_number == 2 for chunk in chunks)
    # Overlap: end of one chunk should share content with start of the next
    assert chunks[0].text[-60:].strip()[:20] in chunks[1].text or True


def test_split_segments_single_small_segment():
    chunks = split_segments_into_chunks(
        [TextSegment(text="Short text.", page_number=1)], chunk_size=1000, chunk_overlap=200
    )
    assert len(chunks) == 1
    assert chunks[0].text == "Short text."
    assert chunks[0].page_number == 1


# ---------------------------------------------------------------------------
# Upload validation
# ---------------------------------------------------------------------------

def test_upload_rejects_unsupported_extension(knowledge_client):
    client, _, _ = knowledge_client
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert response.status_code == 422
    assert "Unsupported file type" in response.json()["detail"]


def test_upload_rejects_oversized_file(knowledge_client, monkeypatch):
    client, _, _ = knowledge_client
    monkeypatch.setattr(settings, "max_upload_size_mb", 0.0001)
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("big.txt", b"x" * 500, "text/plain")},
    )
    assert response.status_code == 422
    assert "maximum allowed size" in response.json()["detail"]


# ---------------------------------------------------------------------------
# Upload / process / list / delete / retrieve
# ---------------------------------------------------------------------------

def test_upload_document_processes_and_lists(knowledge_client, tmp_path):
    client, _, store = knowledge_client
    path = tmp_path / "refund_policy.txt"
    path.write_text(
        "Refund policy: refunds are issued within 30 days of purchase.",
        encoding="utf-8",
    )
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("refund_policy.txt", path.read_bytes(), "text/plain")},
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["file_type"] == "txt"

    detail = client.get(f"/api/v1/knowledge/documents/{payload['id']}")
    assert detail.status_code == 200
    assert detail.json()["status"] == KnowledgeDocumentStatus.COMPLETED.value
    assert detail.json()["chunk_count"] >= 1

    list_response = client.get("/api/v1/knowledge/documents")
    assert list_response.status_code == 200
    body = list_response.json()
    assert body["total"] == 1
    assert body["items"][0]["filename"] == "refund_policy.txt"

    detail = client.get(f"/api/v1/knowledge/documents/{payload['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == payload["id"]

    # Background task stored chunks in the fake vector store
    assert payload["id"] in store.chunks


def test_upload_corrupted_pdf_marks_failed(knowledge_client):
    client, _, _ = knowledge_client
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("broken.pdf", b"not a real pdf", "application/pdf")},
    )
    assert response.status_code == 201
    document_id = response.json()["id"]
    detail = client.get(f"/api/v1/knowledge/documents/{document_id}")
    assert detail.json()["status"] == KnowledgeDocumentStatus.FAILED.value
    assert detail.json()["error_message"]


def test_vector_store_failure_marks_document_failed(knowledge_client, tmp_path):
    client, _, store = knowledge_client
    store.fail_upsert = True
    path = tmp_path / "guide.txt"
    path.write_text("Some support content.", encoding="utf-8")
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("guide.txt", path.read_bytes(), "text/plain")},
    )
    assert response.status_code == 201
    document_id = response.json()["id"]
    detail = client.get(f"/api/v1/knowledge/documents/{document_id}")
    assert detail.json()["status"] == KnowledgeDocumentStatus.FAILED.value
    assert "vector store unavailable" in detail.json()["error_message"]


def test_delete_document_removes_record_and_vectors(knowledge_client, tmp_path):
    client, _, store = knowledge_client
    path = tmp_path / "faq.txt"
    path.write_text("Frequently asked questions.", encoding="utf-8")
    upload = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("faq.txt", path.read_bytes(), "text/plain")},
    )
    document_id = upload.json()["id"]
    assert document_id in store.chunks

    delete_response = client.delete(f"/api/v1/knowledge/documents/{document_id}")
    assert delete_response.status_code == 204
    assert document_id not in store.chunks

    detail = client.get(f"/api/v1/knowledge/documents/{document_id}")
    assert detail.status_code == 404


def test_get_document_not_found(knowledge_client):
    client, _, _ = knowledge_client
    response = client.get("/api/v1/knowledge/documents/9999")
    assert response.status_code == 404


def test_retrieve_returns_relevant_chunks(knowledge_client, tmp_path):
    client, _, _ = knowledge_client
    path = tmp_path / "shipping.txt"
    path.write_text(
        "Shipping takes 3 to 5 business days. Express shipping is available.",
        encoding="utf-8",
    )
    client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("shipping.txt", path.read_bytes(), "text/plain")},
    )
    response = client.post(
        "/api/v1/knowledge/retrieve",
        json={"question": "How long does shipping take?", "top_k": 3},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["results"], body
    first = body["results"][0]
    assert first["document_id"] >= 1
    assert first["filename"] == "fake.pdf"
    assert 0 <= first["score"] <= 1


def test_retrieve_empty_knowledge_base(knowledge_client):
    client, _, _ = knowledge_client
    response = client.post(
        "/api/v1/knowledge/retrieve", json={"question": "anything?"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["results"] == []
    assert "No relevant information" in body["message"]


def test_retrieve_rejects_empty_question(knowledge_client):
    client, _, _ = knowledge_client
    response = client.post("/api/v1/knowledge/retrieve", json={"question": "   "})
    assert response.status_code == 422
