from typing import Any

from app.config import settings
from app.core.exceptions import AppException


class EmbeddingError(AppException):
    """Raised when embedding generation fails or is not configured."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=502)


class EmbeddingService:
    """Generates text embeddings using the Google Gemini embedding API."""

    _BATCH_SIZE = 50

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = settings.google_api_key if api_key is None else api_key
        self.model = settings.embedding_model if model is None else model
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if not self.api_key:
            raise EmbeddingError(
                "GOOGLE_API_KEY is not configured. Set it in Backend/.env to enable "
                "knowledge-base embeddings."
            )
        if self._client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise EmbeddingError(
                    "google-genai is not installed. Run: pip install google-genai"
                ) from exc
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of texts, returning one vector per input text."""
        if not texts:
            return []
        client = self._get_client()
        embeddings: list[list[float]] = []
        for start in range(0, len(texts), self._BATCH_SIZE):
            batch = texts[start : start + self._BATCH_SIZE]
            try:
                response = client.models.embed_content(model=self.model, contents=batch)
            except Exception as exc:
                raise EmbeddingError(f"Failed to generate embeddings: {exc}") from exc
            batch_embeddings = getattr(response, "embeddings", None) or []
            for item in batch_embeddings:
                values = getattr(item, "values", None)
                if values is None:
                    raise EmbeddingError("Embedding provider returned an empty vector.")
                embeddings.append([float(value) for value in values])
        if len(embeddings) != len(texts):
            raise EmbeddingError(
                "Embedding provider returned an unexpected number of vectors."
            )
        return embeddings

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        return self.embed_texts([text])[0]
