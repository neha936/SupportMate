"""Tests for automatic AI analysis + auto-send on follow-up thread messages."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.config import settings
from app.database.models import (
    AIDraftStatus,
    Customer,
    Message,
    SenderType,
    Ticket,
    TicketPriority,
    TicketSource,
    TicketStatus,
)
from app.dependencies import get_gmail_client, get_db_session
from app.integrations.gmail_client import ParsedGmailMessage
from app.services.gmail_sync_service import GmailSyncService

from .test_gmail_sync import FakeGmailClient, _setup_fake_client


def _connect_gmail(client: TestClient, tmp_path: Path) -> FakeGmailClient:
    fake = _setup_fake_client(client, tmp_path)
    client.get("/api/v1/gmail/auth-url")
    resp = client.get("/api/v1/gmail/callback?code=valid_code")
    assert resp.status_code == 200
    return fake


def _seed_thread(db_session, thread_id: str = "thread-1") -> Ticket:
    customer = Customer(name="Jane", email="jane@example.com")
    db_session.add(customer)
    db_session.flush()
    ticket = Ticket(
        customer_id=customer.id,
        subject="Login issue",
        description="Cannot log in",
        status=TicketStatus.OPEN,
        priority=TicketPriority.MEDIUM,
        source=TicketSource.EMAIL,
        gmail_thread_id=thread_id,
    )
    db_session.add(ticket)
    db_session.flush()
    db_session.add(
        Message(
            ticket_id=ticket.id,
            sender_type=SenderType.CUSTOMER,
            sender_email="jane@example.com",
            body="First message",
            gmail_message_id="msg-1",
            gmail_thread_id=thread_id,
        )
    )
    db_session.commit()
    return ticket


def _followup(message_id: str = "msg-2", sender: str = "jane@example.com") -> ParsedGmailMessage:
    return ParsedGmailMessage(
        message_id=message_id,
        thread_id="thread-1",
        subject="Re: Login issue",
        sender_name="Jane",
        sender_email=sender,
        recipient="support@company.com",
        date=None,
        body="Any update on this?",
        is_unread=True,
    )


def test_followup_customer_email_triggers_analysis_and_autosend(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [_followup()]

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)
    monkeypatch.setattr(settings, "ai_confidence_threshold", 0.5)

    draft = SimpleNamespace(id=99, status=AIDraftStatus.PENDING_REVIEW, intent_confidence=0.9)
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent = mock_agent_cls.return_value
        mock_agent.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        mock_agent.generate_draft.assert_called_once_with(ticket.id)
        mock_sender.approve.assert_called_once_with(99)
        mock_sender.send.assert_called_once_with(99)


def test_followup_analysis_only_when_autosend_disabled(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [_followup(message_id="msg-3")]

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", False)

    draft = SimpleNamespace(id=100, status=AIDraftStatus.PENDING_REVIEW, intent_confidence=0.9)
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent_cls.return_value.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        mock_agent_cls.return_value.generate_draft.assert_called_once_with(ticket.id)
        mock_sender.approve.assert_not_called()
        mock_sender.send.assert_not_called()


def test_support_sender_followup_does_not_trigger_ai(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    # Message from the connected support address -> SUPPORT sender type
    fake.messages = [_followup(message_id="msg-4", sender="support@company.com")]

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)

    with patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls:
        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200
        mock_agent_cls.return_value.generate_draft.assert_not_called()


def test_critical_email_generates_draft_but_does_not_autosend(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [
        _followup(message_id="msg-crit", sender="jane@example.com")
    ]
    # Make the follow-up body critical
    fake.messages[0].body = "URGENT: we have a security breach, please help immediately"

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)
    monkeypatch.setattr(settings, "ai_confidence_threshold", 0.5)

    draft = SimpleNamespace(id=200, status=AIDraftStatus.PENDING_REVIEW, intent_confidence=0.95)
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent_cls.return_value.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        # Draft still generated for human review
        mock_agent_cls.return_value.generate_draft.assert_called_once_with(ticket.id)
        # But NEVER auto-approved or auto-sent
        mock_sender.approve.assert_not_called()
        mock_sender.send.assert_not_called()

    # Ticket escalated to HIGH priority for human review
    db_session.expire_all()
    updated = db_session.get(Ticket, ticket.id)
    assert updated.priority == TicketPriority.HIGH


def test_normal_email_autosends_without_approval(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [_followup(message_id="msg-normal")]
    fake.messages[0].body = "What are your business hours?"

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)
    monkeypatch.setattr(settings, "ai_confidence_threshold", 0.5)

    draft = SimpleNamespace(id=201, status=AIDraftStatus.PENDING_REVIEW, intent_confidence=0.9)
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent_cls.return_value.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        mock_agent_cls.return_value.generate_draft.assert_called_once_with(ticket.id)
        mock_sender.approve.assert_called_once_with(201)
        mock_sender.send.assert_called_once_with(201)

    # Priority NOT escalated for normal email
    db_session.expire_all()
    updated = db_session.get(Ticket, ticket.id)
    assert updated.priority == TicketPriority.MEDIUM


def test_low_confidence_followup_still_autosends(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    """Regression: a vague follow-up ('still waiting') with low intent_confidence
    must still auto-send when non-critical — confidence must not block auto-send."""
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [_followup(message_id="msg-wait")]
    fake.messages[0].body = "I am still waiting for your response..."

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)
    monkeypatch.setattr(settings, "ai_confidence_threshold", 0.6)

    # Fresh draft: LOW confidence (below threshold) but not flagged for human review
    draft = SimpleNamespace(
        id=300,
        status=AIDraftStatus.PENDING_REVIEW,
        intent_confidence=0.2,   # below 0.6 threshold — previously blocked auto-send
        requires_human=False,
    )
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent_cls.return_value.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        mock_agent_cls.return_value.generate_draft.assert_called_once_with(ticket.id)
        mock_sender.approve.assert_called_once_with(300)
        mock_sender.send.assert_called_once_with(300)


def test_requires_human_noncritical_still_autosends(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    """requires_human=True but non-critical text -> auto-send anyway (only
    AI_CRITICAL_KEYWORDS hold for human approval)."""
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [_followup(message_id="msg-human")]
    fake.messages[0].body = "Can I please speak to a manager about this?"

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)

    draft = SimpleNamespace(
        id=301,
        status=AIDraftStatus.PENDING_REVIEW,
        intent_confidence=0.9,
        requires_human=True,
    )
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent_cls.return_value.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        mock_agent_cls.return_value.generate_draft.assert_called_once_with(ticket.id)
        mock_sender.approve.assert_called_once_with(301)
        mock_sender.send.assert_called_once_with(301)


def test_vague_followup_with_requires_human_autosends(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    """Exact repro: 'Okay, please let me know once you check.' with
    requires_human=True and non-critical text still auto-sends."""
    ticket = _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    fake.messages = [_followup(message_id="msg-ack")]
    fake.messages[0].body = "Okay, please let me know once you check."

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)

    draft = SimpleNamespace(
        id=302,
        status=AIDraftStatus.PENDING_REVIEW,
        intent_confidence=0.3,
        requires_human=True,
    )
    result = (draft, {})

    with (
        patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls,
        patch("app.services.draft_send_service.DraftSendService") as mock_sender_cls,
    ):
        mock_agent_cls.return_value.generate_draft.return_value = result
        mock_sender = mock_sender_cls.return_value

        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200

        mock_agent_cls.return_value.generate_draft.assert_called_once_with(ticket.id)
        mock_sender.approve.assert_called_once_with(302)
        mock_sender.send.assert_called_once_with(302)


def test_duplicate_message_id_does_not_retrigger_ai(
    client: TestClient, db_session, tmp_path: Path, monkeypatch
) -> None:
    _seed_thread(db_session)
    fake = _connect_gmail(client, tmp_path)
    # msg-1 already exists in the seeded thread -> duplicate, skipped entirely
    fake.messages = [_followup(message_id="msg-1")]

    monkeypatch.setattr(settings, "ai_auto_analyze_enabled", True)
    monkeypatch.setattr(settings, "ai_auto_send_enabled", True)

    with patch("app.services.ai_agent_service.AIAgentService") as mock_agent_cls:
        resp = client.post("/api/v1/gmail/sync", json={})
        assert resp.status_code == 200
        mock_agent_cls.return_value.generate_draft.assert_not_called()
