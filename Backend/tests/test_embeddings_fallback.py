"""Tests for EmbeddingService Gemini -> local fallback behavior."""
from unittest.mock import MagicMock, patch

import pytest

from app.integrations.embeddings import EmbeddingService, _hash_vector


def test_hash_vector_deterministic_and_normalized():
    v1 = _hash_vector("Where is my order?")
    v2 = _hash_vector("Where is my order?")
    assert v1 == v2
    assert len(v1) == 768
    assert abs(sum(x * x for x in v1) ** 0.5 - 1.0) < 1e-6


def test_embed_texts_falls_back_on_failed_precondition():
    svc = EmbeddingService(api_key="test-key")
    fake_client = MagicMock()
    fake_client.models.embed_content.side_effect = Exception(
        "400 FAILED_PRECONDITION. {'error': {'message': 'precondition failed'}}"
    )
    svc._client = fake_client

    vecs = svc.embed_texts(["hello world", "refund policy"])

    assert svc.backend == "local"
    assert len(vecs) == 2
    assert all(len(v) == 768 for v in vecs)


def test_embed_texts_stays_local_after_fallback():
    svc = EmbeddingService(api_key="test-key")
    svc.backend = "local"
    vecs = svc.embed_texts(["query text"])
    assert len(vecs) == 1 and len(vecs[0]) == 768


def test_embed_texts_missing_api_key_falls_back():
    svc = EmbeddingService(api_key="")
    with patch("app.integrations.embeddings.settings") as mock_settings:
        mock_settings.google_api_key = ""
        mock_settings.gemini_api_key = ""
        mock_settings.embedding_model = "gemini-embedding-001"
        svc.api_key = ""
        vecs = svc.embed_texts(["no key text"])
    # Missing key should not hard-fail; local fallback keeps KB usable.
    assert svc.backend == "local"
    assert len(vecs[0]) == 768


def test_gemini_success_path_unchanged():
    svc = EmbeddingService(api_key="test-key")
    fake_client = MagicMock()
    item = MagicMock()
    item.values = [0.1] * 3072
    fake_client.models.embed_content.return_value = MagicMock(embeddings=[item])
    svc._client = fake_client

    vecs = svc.embed_texts(["gemini works"])
    assert svc.backend == "gemini"
    assert len(vecs[0]) == 3072
