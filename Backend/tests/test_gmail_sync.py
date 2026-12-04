from pathlib import Path

from fastapi.testclient import TestClient

from app.core.exceptions import GmailAPIError, GmailAuthError
from app.dependencies import get_gmail_client
from app.integrations.gmail_client import ParsedGmailMessage


class FakeGmailClient:
    """In-memory mock GmailClient for testing OAuth and email synchronization."""

    def __init__(self, token_path: Path, connected_email: str = "support@company.com") -> None:
        self.token_path = token_path
        self.connected_email = connected_email
        self.messages: list[ParsedGmailMessage] = []
        self.raise_on_fetch: Exception | None = None

    def get_authorization_url(self) -> tuple[str, str]:
        return (
            "https://accounts.google.com/o/oauth2/auth?client_id=mock&scope=gmail.readonly",
            "mock_state_123",
        )

    def exchange_code_for_credentials(self, code: str) -> dict[str, str | None]:
        if code == "bad_code":
            raise GmailAuthError("Invalid authorization code.")
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text('{"token":"secret-mock-token"}', encoding="utf-8")
        return {"email": self.connected_email}

    def has_credentials(self) -> bool:
        return self.token_path.is_file()

    def get_granted_scopes(self) -> list[str]:
        return [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
        ]

    def delete_credentials(self) -> None:
        if self.token_path.is_file():
            self.token_path.unlink()

    def fetch_messages(
        self,
        query: str = "in:inbox",
        max_results: int = 20,
    ) -> list[ParsedGmailMessage]:
        if self.raise_on_fetch is not None:
            raise self.raise_on_fetch
        return self.messages[:max_results]


def _setup_fake_client(client: TestClient, tmp_path: Path) -> FakeGmailClient:
    fake = FakeGmailClient(token_path=tmp_path / "gmail_token.json")
    client.app.dependency_overrides[get_gmail_client] = lambda: fake
    return fake


def test_gmail_oauth_flow_and_status_do_not_expose_tokens(
    client: TestClient, tmp_path: Path
) -> None:
    fake = _setup_fake_client(client, tmp_path)

    # Initially disconnected
    status_resp = client.get("/api/v1/gmail/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["connected"] is False
    assert status_resp.json()["email"] is None

    # Auth URL
    auth_resp = client.get("/api/v1/gmail/auth-url")
    assert auth_resp.status_code == 200
    assert "accounts.google.com" in auth_resp.json()["auth_url"]
    assert auth_resp.json()["state"] == "mock_state_123"

    # Callback
    cb_resp = client.get("/api/v1/gmail/callback?code=valid_code")
    assert cb_resp.status_code == 200
    cb_data = cb_resp.json()
    assert cb_data["connected"] is True
    assert cb_data["email"] == "support@company.com"
    assert "secret-mock-token" not in cb_resp.text
    assert fake.has_credentials() is True

    # Connected status
    connected_status = client.get("/api/v1/gmail/status")
    assert connected_status.status_code == 200
    assert connected_status.json()["connected"] is True
    assert connected_status.json()["email"] == "support@company.com"
    assert "secret-mock-token" not in connected_status.text

    # Disconnect
    disc_resp = client.post("/api/v1/gmail/disconnect")
    assert disc_resp.status_code == 200
    assert disc_resp.json()["connected"] is False
    assert fake.has_credentials() is False

    # Alias callback route (/auth/google/callback) also connects cleanly
    alias_cb_resp = client.get("/auth/google/callback?code=valid_code")
    assert alias_cb_resp.status_code == 200
    assert alias_cb_resp.json()["connected"] is True
    assert alias_cb_resp.json()["email"] == "support@company.com"


def test_sync_creates_customer_ticket_and_handles_thread_replies_and_duplicates(
    client: TestClient, tmp_path: Path
) -> None:
    fake = _setup_fake_client(client, tmp_path)
    assert client.get("/api/v1/gmail/callback?code=ok").status_code == 200

    # First email from a new customer starts a new thread
    fake.messages = [
        ParsedGmailMessage(
            message_id="gm_msg_1",
            thread_id="gm_thread_1",
            subject="Broken checkout button",
            sender_name="Alice Buyer",
            sender_email="alice.buyer@example.com",
            recipient="support@company.com",
            date="Wed, 02 Dec 2026 11:00:00 +0000",
            body="The checkout button does nothing when clicked.",
            is_unread=True,
        )
    ]

    sync1 = client.post("/api/v1/gmail/sync")
    assert sync1.status_code == 200
    s1 = sync1.json()
    assert s1["status"] == "success"
    assert s1["emails_fetched"] == 1
    assert s1["tickets_created"] == 1
    assert s1["messages_added"] == 1
    assert s1["duplicates_skipped"] == 0

    # Verify customer & ticket created
    customers = client.get("/api/v1/customers").json()
    assert customers["total"] == 1
    assert customers["items"][0]["name"] == "Alice Buyer"
    assert customers["items"][0]["email"] == "alice.buyer@example.com"

    tickets = client.get("/api/v1/tickets").json()
    assert tickets["total"] == 1
    ticket_id = tickets["items"][0]["id"]
    assert tickets["items"][0]["source"] == "email"
    assert tickets["items"][0]["gmail_thread_id"] == "gm_thread_1"

    # Re-sync same message -> duplicate skipped, no new ticket or message
    sync2 = client.post("/api/v1/gmail/sync")
    assert sync2.status_code == 200
    s2 = sync2.json()
    assert s2["emails_fetched"] == 1
    assert s2["tickets_created"] == 0
    assert s2["messages_added"] == 0
    assert s2["duplicates_skipped"] == 1

    # Reply arrives in the same Gmail thread
    fake.messages.insert(
        0,
        ParsedGmailMessage(
            message_id="gm_msg_2",
            thread_id="gm_thread_1",
            subject="Re: Broken checkout button",
            sender_name="Alice Buyer",
            sender_email="alice.buyer@example.com",
            recipient="support@company.com",
            date="Wed, 02 Dec 2026 11:15:00 +0000",
            body="I also tried Firefox and got the same error.",
            is_unread=True,
        ),
    )

    sync3 = client.post("/api/v1/gmail/sync")
    assert sync3.status_code == 200
    s3 = sync3.json()
    assert s3["emails_fetched"] == 2
    assert s3["tickets_created"] == 0
    assert s3["messages_added"] == 1
    assert s3["duplicates_skipped"] == 1

    ticket_details = client.get(f"/api/v1/tickets/{ticket_id}").json()
    assert len(ticket_details["messages"]) == 2
    assert ticket_details["messages"][0]["gmail_message_id"] == "gm_msg_1"
    assert ticket_details["messages"][1]["gmail_message_id"] == "gm_msg_2"
    assert "Firefox" in ticket_details["messages"][1]["body"]

    # Verify sync history recorded all 3 runs
    history_resp = client.get("/api/v1/gmail/sync-history")
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert history["total"] == 3
    assert history["items"][0]["messages_added"] == 1
    assert history["items"][0]["duplicates_skipped"] == 1
    assert history["items"][0]["completed_at"] is not None


def test_sync_records_failure_history_on_gmail_api_error(
    client: TestClient, tmp_path: Path
) -> None:
    fake = _setup_fake_client(client, tmp_path)
    assert client.get("/api/v1/gmail/callback?code=ok").status_code == 200

    fake.raise_on_fetch = GmailAPIError("Gmail API error (HTTP 503): Backend Error")
    resp = client.post("/api/v1/gmail/sync", json={"query": "in:inbox is:unread", "max_results": 5})
    assert resp.status_code == 502
    assert "503" in resp.json()["detail"]

    status_data = client.get("/api/v1/gmail/status").json()
    assert status_data["last_sync_status"] == "failed"
    assert "503" in status_data["last_sync_error"]

    history = client.get("/api/v1/gmail/sync-history").json()
    assert history["total"] == 1
    assert history["items"][0]["status"] == "failed"
    assert history["items"][0]["search_query"] == "in:inbox is:unread"
    assert "503" in history["items"][0]["error_message"]


def test_sync_requires_connected_gmail(client: TestClient, tmp_path: Path) -> None:
    _setup_fake_client(client, tmp_path)
    resp = client.post("/api/v1/gmail/sync")
    assert resp.status_code == 401
    assert "not connected" in resp.json()["detail"].lower()


def test_sync_reopens_resolved_ticket_and_labels_support_sender(
    client: TestClient, tmp_path: Path
) -> None:
    fake = _setup_fake_client(client, tmp_path)
    assert client.get("/api/v1/gmail/callback?code=ok").status_code == 200

    fake.messages = [
        ParsedGmailMessage(
            message_id="gm_open_1",
            thread_id="gm_thread_reopen",
            subject="Account locked",
            sender_name="Dana User",
            sender_email="dana@example.com",
            recipient="support@company.com",
            date=None,
            body="My account is locked.",
            is_unread=True,
        )
    ]
    assert client.post("/api/v1/gmail/sync").status_code == 200
    ticket_id = client.get("/api/v1/tickets").json()["items"][0]["id"]

    # Mark ticket resolved
    assert (
        client.patch(f"/api/v1/tickets/{ticket_id}", json={"status": "resolved"}).status_code
        == 200
    )

    # Support reply + customer follow-up arrive in same thread
    fake.messages = [
        ParsedGmailMessage(
            message_id="gm_cust_followup",
            thread_id="gm_thread_reopen",
            subject="Re: Account locked",
            sender_name="Dana User",
            sender_email="dana@example.com",
            recipient="support@company.com",
            date=None,
            body="Actually it locked again!",
            is_unread=True,
        ),
        ParsedGmailMessage(
            message_id="gm_sup_reply",
            thread_id="gm_thread_reopen",
            subject="Re: Account locked",
            sender_name="Support Team",
            sender_email="support@company.com",
            recipient="dana@example.com",
            date=None,
            body="We unlocked your account.",
            is_unread=False,
        ),
    ]
    sync_resp = client.post("/api/v1/gmail/sync")
    assert sync_resp.status_code == 200
    assert sync_resp.json()["messages_added"] == 2

    details = client.get(f"/api/v1/tickets/{ticket_id}").json()
    assert details["status"] == "open"
    sender_types = [m["sender_type"] for m in details["messages"]]
    assert sender_types == ["customer", "support", "customer"]


def test_sync_prevents_overlapping_jobs(client: TestClient, tmp_path: Path) -> None:
    from app.services import gmail_sync_service

    _setup_fake_client(client, tmp_path)
    assert client.get("/api/v1/gmail/callback?code=ok").status_code == 200

    assert gmail_sync_service._sync_lock.acquire(blocking=False)
    try:
        resp = client.post("/api/v1/gmail/sync")
        assert resp.status_code == 409
        assert "already in progress" in resp.json()["detail"].lower()
    finally:
        gmail_sync_service._sync_lock.release()
