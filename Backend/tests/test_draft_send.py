import pytest
from sqlalchemy import select

from app.core.exceptions import GmailAPIError, GmailAuthError, ValidationError
from app.database.models import (
    AIDraft,
    AIDraftStatus,
    Customer,
    Message,
    SenderType,
    Ticket,
    TicketPriority,
    TicketStatus,
)
from app.services.draft_send_service import DraftSendService


class FakeGmail:
    def __init__(self, result=None, error=None):
        self.result = result or {"id": "gmail-sent-1", "threadId": "gmail-thread-1"}
        self.error = error
        self.calls = []

    def send_reply(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.result


@pytest.fixture()
def send_setup(db_session):
    customer = Customer(name="Jane Doe", email="jane@example.com")
    db_session.add(customer)
    db_session.commit()
    db_session.refresh(customer)

    ticket = Ticket(
        customer_id=customer.id,
        subject="Where is my order?",
        description="Order status question.",
        status=TicketStatus.OPEN,
        priority=TicketPriority.MEDIUM,
        gmail_thread_id="gmail-thread-1",
    )
    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    db_session.add(Message(
        ticket_id=ticket.id,
        sender_type=SenderType.CUSTOMER,
        sender_email=customer.email,
        body="Where is my order ORD-1001?",
        gmail_message_id="orig-msg-1",
        gmail_thread_id="gmail-thread-1",
    ))
    db_session.commit()

    draft = AIDraft(
        ticket_id=ticket.id,
        reply_text="Your order has shipped and should arrive by Dec 5.",
        intent="order_status",
        intent_confidence=0.9,
        status=AIDraftStatus.PENDING_REVIEW,
    )
    db_session.add(draft)
    db_session.commit()
    db_session.refresh(draft)

    return {"db": db_session, "customer": customer, "ticket": ticket, "draft": draft}


def make_draft(db, ticket_id, status=AIDraftStatus.APPROVED, text="Hello, here is your reply."):
    draft = AIDraft(ticket_id=ticket_id, reply_text=text, intent="general_inquiry",
                    intent_confidence=0.8, status=status)
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


# ---------------- approve / reject ----------------

def test_approve_draft(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    service = DraftSendService(db, gmail_client=FakeGmail())
    approved = service.approve(draft.id)
    assert approved.status == AIDraftStatus.APPROVED
    assert approved.approved_at is not None


def test_approve_already_sent_rejected(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.SENT
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail())
    with pytest.raises(ValidationError):
        service.approve(draft.id)


def test_reject_draft_with_reason(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    service = DraftSendService(db, gmail_client=FakeGmail())
    rejected = service.reject(draft.id, reason="Tone is too casual")
    assert rejected.status == AIDraftStatus.REJECTED
    assert rejected.rejected_at is not None
    assert rejected.rejection_reason == "Tone is too casual"


# ---------------- send validation ----------------

def test_send_unapproved_draft_fails(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]  # pending_review
    service = DraftSendService(db, gmail_client=FakeGmail())
    with pytest.raises(ValidationError, match="approved"):
        service.send(draft.id)


def test_send_rejected_draft_fails(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.REJECTED
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail())
    with pytest.raises(ValidationError, match="Rejected"):
        service.send(draft.id)


def test_send_already_sent_fails(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.SENT
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail())
    with pytest.raises(ValidationError, match="already been sent"):
        service.send(draft.id)


def test_send_missing_gmail_thread_fails(send_setup):
    db, ticket, draft = send_setup["db"], send_setup["ticket"], send_setup["draft"]
    ticket.gmail_thread_id = None
    draft.status = AIDraftStatus.APPROVED
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail())
    with pytest.raises(ValidationError, match="no Gmail thread"):
        service.send(draft.id)


def test_send_missing_recipient_fails(send_setup):
    db, customer, draft = send_setup["db"], send_setup["customer"], send_setup["draft"]
    customer.email = ""
    draft.status = AIDraftStatus.APPROVED
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail())
    with pytest.raises(ValidationError, match="recipient"):
        service.send(draft.id)


# ---------------- send success ----------------

def test_send_approved_draft_success(send_setup):
    db, draft, ticket = send_setup["db"], send_setup["draft"], send_setup["ticket"]
    draft.status = AIDraftStatus.APPROVED
    db.commit()
    gmail = FakeGmail()
    service = DraftSendService(db, gmail_client=gmail)

    sent_draft, info = service.send(draft.id)

    assert sent_draft.status == AIDraftStatus.SENT
    assert sent_draft.sent_at is not None
    assert sent_draft.sent_gmail_message_id == "gmail-sent-1"
    assert info["gmail_message_id"] == "gmail-sent-1"
    assert info["recipient"] == "jane@example.com"

    # Gmail called with correct threading + recipient (never LLM-supplied)
    call = gmail.calls[0]
    assert call["to_email"] == "jane@example.com"
    assert call["thread_id"] == "gmail-thread-1"
    assert call["in_reply_to"] == "orig-msg-1"
    assert call["subject"] == ticket.subject

    # Sent reply recorded in ticket history exactly once
    messages = list(db.scalars(
        select(Message).where(Message.ticket_id == ticket.id,
                              Message.gmail_message_id == "gmail-sent-1")
    ).all())
    assert len(messages) == 1
    assert messages[0].sender_type == SenderType.SUPPORT
    assert messages[0].body == draft.reply_text


def test_send_failed_draft_retries(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.FAILED  # retryable
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail())
    sent_draft, _ = service.send(draft.id)
    assert sent_draft.status == AIDraftStatus.SENT


def test_duplicate_send_blocked(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.APPROVED
    db.commit()
    gmail = FakeGmail()
    service = DraftSendService(db, gmail_client=gmail)
    service.send(draft.id)
    with pytest.raises(ValidationError, match="already been sent"):
        service.send(draft.id)
    assert len(gmail.calls) == 1  # Gmail called exactly once


# ---------------- failure handling ----------------

def test_gmail_disconnected_marks_failed(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.APPROVED
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail(error=GmailAuthError("not connected")))
    with pytest.raises(Exception):
        service.send(draft.id)
    db.refresh(draft)
    assert draft.status == AIDraftStatus.FAILED
    assert draft.send_error


def test_gmail_api_failure_marks_failed(send_setup):
    db, draft = send_setup["db"], send_setup["draft"]
    draft.status = AIDraftStatus.APPROVED
    db.commit()
    service = DraftSendService(db, gmail_client=FakeGmail(error=GmailAPIError("HTTP 500")))
    with pytest.raises(Exception):
        service.send(draft.id)
    db.refresh(draft)
    assert draft.status == AIDraftStatus.FAILED
    assert "HTTP 500" in draft.send_error


def test_send_draft_not_found(db_session):
    service = DraftSendService(db_session, gmail_client=FakeGmail())
    from app.core.exceptions import NotFoundError
    with pytest.raises(NotFoundError):
        service.send(99999)


def test_gmail_send_reply_builds_threaded_mime(monkeypatch):
    """GmailClient.send_reply builds a MIME message with Re: subject and
    threading headers, sent inside the original thread."""
    import base64
    from email import message_from_bytes
    from app.integrations.gmail_client import GmailClient

    captured = {}

    class FakeMessages:
        def send(self, userId, body):
            captured["body"] = body
            class R:
                def execute(self):
                    return {"id": "sent-1", "threadId": body.get("threadId")}
            return R()

    class FakeService:
        def users(self):
            class U:
                def messages(self):
                    return FakeMessages()
            return U()

    client = GmailClient()
    monkeypatch.setattr(client, "load_credentials", lambda: object())
    monkeypatch.setattr(client, "_build_service", lambda creds: FakeService())

    result = client.send_reply(
        to_email="jane@example.com",
        subject="Where is my order?",
        body_text="Your order shipped.",
        thread_id="thread-9",
        in_reply_to="orig-9",
        references="orig-9",
    )
    assert result == {"id": "sent-1", "threadId": "thread-9"}
    assert captured["body"]["threadId"] == "thread-9"

    raw = base64.urlsafe_b64decode(captured["body"]["raw"].encode()).decode()
    mime = message_from_bytes(raw.encode())
    assert mime["To"] == "jane@example.com"
    assert mime["Subject"] == "Re: Where is my order?"
    assert mime["In-Reply-To"] == "orig-9"
    assert mime["References"] == "orig-9"
    assert "Your order shipped." in mime.get_payload(decode=True).decode()
