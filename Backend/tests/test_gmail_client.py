import base64
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

from app.core.exceptions import GmailAPIError, GmailAuthError
from app.integrations.gmail_client import (
    GmailClient,
    html_to_text,
    parse_gmail_message,
    parse_sender,
)


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def test_parse_sender_variants() -> None:
    assert parse_sender('"Jane Doe" <Jane.Doe@Example.com>') == ("Jane Doe", "jane.doe@example.com")
    assert parse_sender("support.user@example.org") == ("support.user", "support.user@example.org")
    assert parse_sender("") == ("Unknown Sender", "")


def test_html_to_text_extracts_readable_content() -> None:
    html_body = (
        "<html><head><style>body{color:red;}</style></head>"
        "<body><p>Hello <b>Team</b>,</p>"
        "<div>My order #1234 is delayed.<br>Please help!</div>"
        "<script>alert('x')</script></body></html>"
    )
    text = html_to_text(html_body)
    assert "Hello Team," in text
    assert "My order #1234 is delayed." in text
    assert "Please help!" in text
    assert "alert" not in text
    assert "color:red" not in text


def test_parse_gmail_message_plain_text() -> None:
    raw = {
        "id": "msg_100",
        "threadId": "thread_100",
        "labelIds": ["INBOX", "UNREAD"],
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "From", "value": "Alice Customer <alice@example.com>"},
                {"name": "To", "value": "help@supportmate.ai"},
                {"name": "Subject", "value": "Cannot reset my password"},
                {"name": "Date", "value": "Wed, 02 Dec 2026 10:00:00 +0000"},
            ],
            "body": {"data": _b64("Hi team, I need help resetting my password.")},
        },
    }

    parsed = parse_gmail_message(raw)
    assert parsed.message_id == "msg_100"
    assert parsed.thread_id == "thread_100"
    assert parsed.sender_name == "Alice Customer"
    assert parsed.sender_email == "alice@example.com"
    assert parsed.recipient == "help@supportmate.ai"
    assert parsed.subject == "Cannot reset my password"
    assert parsed.body == "Hi team, I need help resetting my password."
    assert parsed.is_unread is True


def test_parse_gmail_message_multipart_html_fallback() -> None:
    raw = {
        "id": "msg_200",
        "threadId": "thread_200",
        "labelIds": ["INBOX"],
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "bob@example.com"},
                {"name": "Subject", "value": ""},
            ],
            "parts": [
                {"mimeType": "text/plain", "body": {"data": _b64("   ")}},
                {
                    "mimeType": "text/html",
                    "body": {"data": _b64("<p>Hello from <strong>HTML</strong> email!</p>")},
                },
            ],
        },
    }

    parsed = parse_gmail_message(raw)
    assert parsed.sender_name == "bob"
    assert parsed.sender_email == "bob@example.com"
    assert parsed.subject == "(No Subject)"
    assert parsed.body == "Hello from HTML email!"
    assert parsed.is_unread is False


def test_gmail_client_raises_auth_error_when_not_connected(tmp_path: Path) -> None:
    client = GmailClient(
        client_id="cid",
        client_secret="csecret",
        redirect_uri="http://127.0.0.1:8000/api/v1/gmail/callback",
        token_path=tmp_path / "missing_token.json",
    )
    with pytest.raises(GmailAuthError):
        client.fetch_messages()


def test_gmail_client_handles_http_error_and_refresh_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token_file = tmp_path / "token.json"
    token_file.write_text("{}", encoding="utf-8")

    client = GmailClient(
        client_id="cid",
        client_secret="csecret",
        redirect_uri="http://127.0.0.1:8000/api/v1/gmail/callback",
        token_path=token_file,
    )

    fake_creds = MagicMock(valid=True, expired=False)
    monkeypatch.setattr(client, "load_credentials", lambda: fake_creds)

    # 1. Simulate Gmail API 500 HttpError
    http_err = HttpError(resp=SimpleNamespace(status=500, reason="Server Error"), content=b"boom")
    failing_service = MagicMock()
    failing_service.users.return_value.messages.return_value.list.return_value.execute.side_effect = (
        http_err
    )
    monkeypatch.setattr(client, "_build_service", lambda _c: failing_service)

    with pytest.raises(GmailAPIError) as api_exc:
        client.fetch_messages()
    assert "500" in api_exc.value.message

    # 2. Simulate Gmail API 401 HttpError -> GmailAuthError
    auth_http_err = HttpError(
        resp=SimpleNamespace(status=401, reason="Unauthorized"), content=b"unauth"
    )
    failing_service.users.return_value.messages.return_value.list.return_value.execute.side_effect = (
        auth_http_err
    )
    with pytest.raises(GmailAuthError):
        client.fetch_messages()

    # 3. Simulate RefreshError
    failing_service.users.return_value.messages.return_value.list.return_value.execute.side_effect = (
        RefreshError("token revoked")
    )
    with pytest.raises(GmailAuthError):
        client.fetch_messages()
