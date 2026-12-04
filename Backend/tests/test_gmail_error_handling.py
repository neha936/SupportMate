"""Tests for Gmail API error surfacing and OAuth scope reporting."""

import json
from unittest.mock import patch

import httplib2
import pytest
from fastapi.testclient import TestClient
from googleapiclient.errors import HttpError

from app.core.exceptions import GmailAPIError, GmailAuthError
from app.integrations.gmail_client import GmailClient
from app.main import create_app
from app.services.gmail_sync_service import GmailSyncService


def _make_http_error(status: int, payload: dict) -> HttpError:
    resp = httplib2.Response({"status": str(status), "reason": "error"})
    return HttpError(resp, json.dumps(payload).encode("utf-8"))


def test_403_surfaces_google_reason():
    client = GmailClient(client_id="id", client_secret="secret", token_path="/tmp/x.json")
    exc = _make_http_error(403, {"error": {"errors": [{"reason": "accessNotConfigured", "message": "Gmail API has not been used"}], "message": "Gmail API has not been used", "status": "PERMISSION_DENIED"}})
    with pytest.raises(GmailAuthError) as raised:
        client._handle_http_error(exc)
    assert "accessNotConfigured" in str(raised.value)
    assert "403" in str(raised.value)


def test_403_insufficient_permissions_reason():
    client = GmailClient(client_id="id", client_secret="secret", token_path="/tmp/x.json")
    exc = _make_http_error(403, {"error": {"errors": [{"reason": "insufficientPermissions", "message": "Request had insufficient authentication scopes"}], "message": "insufficient", "status": "PERMISSION_DENIED"}})
    with pytest.raises(GmailAuthError) as raised:
        client._handle_http_error(exc)
    assert "insufficientPermissions" in str(raised.value)


def test_non_auth_error_includes_detail():
    client = GmailClient(client_id="id", client_secret="secret", token_path="/tmp/x.json")
    exc = _make_http_error(500, {"error": {"message": "backend error", "status": "INTERNAL"}})
    with pytest.raises(GmailAPIError) as raised:
        client._handle_http_error(exc)
    assert "500" in str(raised.value)


def test_get_granted_scopes_reads_token(tmp_path):
    token = tmp_path / "gmail_token.json"
    token.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send"]}))
    client = GmailClient(client_id="id", client_secret="secret", token_path=str(token))
    scopes = client.get_granted_scopes()
    assert "https://www.googleapis.com/auth/gmail.send" in scopes
    assert "https://www.googleapis.com/auth/gmail.readonly" in scopes


def test_get_granted_scopes_missing_file(tmp_path):
    client = GmailClient(client_id="id", client_secret="secret", token_path=str(tmp_path / "nope.json"))
    assert client.get_granted_scopes() == []


def test_status_includes_scopes(tmp_path):
    from app.database.database import SessionLocal
    from app.database.models import GmailConnection

    app = create_app()
    db = SessionLocal()
    try:
        db.add(GmailConnection(email="a@b.com", is_connected=True))
        db.commit()
    finally:
        db.close()
    with patch("app.services.gmail_sync_service.GmailClient") as mock_cls:
        instance = mock_cls.return_value
        instance.has_credentials.return_value = True
        instance.get_granted_scopes.return_value = ["https://www.googleapis.com/auth/gmail.readonly"]
        client = TestClient(app)
        resp = client.get("/api/v1/gmail/status")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data["granted_scopes"], list)
        assert isinstance(data["required_scopes"], list)
        assert "https://www.googleapis.com/auth/gmail.send" in data["required_scopes"]
        assert isinstance(data["missing_scopes"], list)
