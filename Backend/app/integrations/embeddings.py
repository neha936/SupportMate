import hashlib
import logging
import math
import re
from typing import Any

from app.config import settings
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)


class EmbeddingError(AppException):
    """Raised when embedding generation fails or is not configured."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=502)


def _hash_vector(text: str, dim: int = 768) -> list[float]:
    """Deterministic local embedding: hashed word uni/bi-grams + char n-grams,
    L2-normalized. No external deps — safe for Render free tier."""
    vec = [0.0] * dim
    words = re.findall(r"[a-z0-9]+", text.lower())
    tokens = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
    for tok in tokens:
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % dim] += 1.0
    compact = re.sub(r"\s+", " ", text.lower())
    for n in (3, 4, 5):
        for i in range(max(0, len(compact) - n + 1)):
            gram = compact[i:i + n]
            if gram.strip():
                h = int(hashlib.md5(gram.encode()).hexdigest(), 16)
                vec[h % dim] += 0.25
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class EmbeddingService:
    """Generates text embeddings via Gemini, with an automatic deterministic
    local fallback so KB upload/RAG never hard-fails on embedding API issues."""

    _BATCH_SIZE = 50
    LOCAL_DIM = 768

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = (settings.google_api_key or settings.gemini_api_key
                        if api_key is None else api_key)
        self.model = settings.embedding_model if model is None else model
        self._client: Any | None = None
        # "gemini" or "local" — sticky once fallback activates so all vectors
        # in a session share one dimension space.
        self.backend = "gemini"

    @property
    def dimension(self) -> int:
        return self.LOCAL_DIM if self.backend == "local" else 3072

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

    def _activate_local_fallback(self, reason: str) -> None:
        if self.backend != "local":
            logger.warning("Gemini embeddings unavailable (%s) — "
                           "switching to deterministic local embeddings", reason)
            self.backend = "local"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of texts, returning one vector per input text."""
        if not texts:
            return []
        if self.backend == "local":
            return [_hash_vector(t) for t in texts]

        try:
            client = self._get_client()
        except Exception as exc:
            logger.warning("Gemini embedding client unavailable (%s) — using local fallback", exc)
            self._activate_local_fallback(str(exc)[:300])
            return [_hash_vector(t) for t in texts]
        embeddings: list[list[float]] = []
        try:
            for start in range(0, len(texts), self._BATCH_SIZE):
                batch = texts[start : start + self._BATCH_SIZE]
                try:
                    response = client.models.embed_content(model=self.model, contents=batch)
                except Exception as exc:
                    logger.warning("Gemini embed_content failed: %s", exc)
                    self._activate_local_fallback(str(exc)[:300])
                    return [_hash_vector(t) for t in texts]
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
        except EmbeddingError:
            raise
        except Exception as exc:
            logger.warning("Gemini embedding path failed (%s) — using local fallback", exc)
            self._activate_local_fallback(str(exc)[:300])
            return [_hash_vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        return self.embed_texts([text])[0]
