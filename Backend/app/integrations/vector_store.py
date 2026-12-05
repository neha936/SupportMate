from typing import Any

from app.config import settings
from app.core.exceptions import AppException


class VectorStoreError(AppException):
    """Raised when the vector database is unavailable."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=502)


class VectorStore:
    """Persistent ChromaDB wrapper for knowledge-base chunk embeddings."""

    COLLECTION_NAME = "supportmate_knowledge"
    LOCAL_COLLECTION_NAME = "supportmate_knowledge_local"

    def __init__(self, persist_directory: str | None = None,
                 collection_name: str | None = None) -> None:
        self.persist_directory = (
            settings.chromadb_persist_directory
            if persist_directory is None
            else persist_directory
        )
        self.collection_name = collection_name or self.COLLECTION_NAME
        self._client: Any | None = None
        self._collection: Any | None = None

    def _get_collection(self) -> Any:
        if self._collection is None:
            try:
                import chromadb
            except ImportError as exc:
                raise VectorStoreError(
                    "ChromaDB is not installed. Run: pip install chromadb"
                ) from exc
            self._client = chromadb.PersistentClient(path=self.persist_directory)
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert_chunks(self, document_id: int, filename: str, chunks: list[dict]) -> int:
        """Store chunks with embeddings. Chunk ids are deterministic per document
        and index, so reprocessing replaces previous vectors instead of duplicating."""
        if not chunks:
            return 0
        collection = self._get_collection()
        collection.upsert(
            ids=[chunk["id"] for chunk in chunks],
            embeddings=[chunk["embedding"] for chunk in chunks],
            documents=[chunk["text"] for chunk in chunks],
            metadatas=[
                {
                    "document_id": str(document_id),
                    "filename": filename,
                    "page_number": str(chunk.get("page_number") or ""),
                    "chunk_index": str(chunk["chunk_index"]),
                }
                for chunk in chunks
            ],
        )
        return len(chunks)

    def delete_by_document(self, document_id: int) -> None:
        """Remove all vector chunks belonging to a document."""
        collection = self._get_collection()
        collection.delete(where={"document_id": str(document_id)})

    def query(
        self,
        embedding: list[float],
        top_k: int,
        document_id: int | None = None,
    ) -> list[dict]:
        """Similarity search returning chunks with cosine similarity scores."""
        collection = self._get_collection()
        where = {"document_id": str(document_id)} if document_id is not None else None
        response = collection.query(
            query_embeddings=[embedding],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        results: list[dict] = []
        ids = response.get("ids") or [[]]
        documents = response.get("documents") or [[]]
        metadatas = response.get("metadatas") or [[]]
        distances = response.get("distances") or [[]]

        for index in range(len(ids[0])):
            metadata = metadatas[0][index] if index < len(metadatas[0]) else {}
            distance = distances[0][index] if index < len(distances[0]) else 1.0
            page_raw = metadata.get("page_number", "")
            results.append(
                {
                    "chunk_id": ids[0][index],
                    "document_id": int(metadata.get("document_id") or 0),
                    "filename": metadata.get("filename") or "",
                    "page_number": int(page_raw) if page_raw not in ("", None) else None,
                    "chunk_index": int(metadata.get("chunk_index") or 0),
                    "text": documents[0][index] if index < len(documents[0]) else "",
                    "score": max(0.0, round(1.0 - float(distance), 4)),
                }
            )
        return results
