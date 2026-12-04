import json
import pytest
from fastapi.testclient import TestClient

from app.database.models import AIDraft, AIDraftStatus, Customer, Message, Ticket, TicketStatus, TicketPriority, SenderType
from app.dependencies import get_knowledge_service
from app.schemas.ai_schema import IntentClassification
from app.services.ai_agent_service import AIAgentService
from app.services.ai_tools import AITools
from app.services.knowledge_service import KnowledgeService


class FakeLLM:
    """Scripted fake LLM: returns queued JSON responses per generate_json call."""
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.calls = 0
    def generate_json(self, prompt, system_instruction=None):
        self.calls += 1
        if self.responses:
            r = self.responses.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return {"intent": "general_inquiry", "confidence": 0.9, "summary": "s",
                "requires_additional_info": False, "needs_human_agent": False,
                "reply": "Thank you for contacting us.", "tool_calls": []}
    def generate_text(self, prompt, system_instruction=None, temperature=0.4):
        return json.dumps(self.generate_json(prompt, system_instruction))


@pytest.fixture()
def ai_client(client, db_session):
    # seed a ticket + customer + message
    customer = Customer(name="Jane Doe", email="jane@example.com")
    db_session.add(customer); db_session.commit(); db_session.refresh(customer)
    ticket = Ticket(customer_id=customer.id, subject="Where is my order?",
                    description="Customer asking about order status.",
                    status=TicketStatus.OPEN, priority=TicketPriority.MEDIUM)
    db_session.add(ticket); db_session.commit(); db_session.refresh(ticket)
    db_session.add(Message(ticket_id=ticket.id, sender_type=SenderType.CUSTOMER,
                           body="Where is my order ORD-1001? It was supposed to arrive last week."))
    db_session.commit()

    fake_llm = FakeLLM([
        {"intent": "order_status", "confidence": 0.95, "summary": "Customer asks order status",
         "requires_additional_info": False, "needs_human_agent": False},
        {"tool_calls": [{"name": "order_lookup", "arguments": {"order_id": "ORD-1001"}}]},
        {"tool_calls": []},
        {"reply": "Your order ORD-1001 has shipped and is estimated to arrive by 2026-12-05."},
    ])
    knowledge = KnowledgeService(db_session)
    agent = AIAgentService(db_session, llm=fake_llm, knowledge=knowledge)
    from app.api.v1.endpoints import ai as ai_endpoints
    client.app.dependency_overrides[ai_endpoints._agent] = lambda: agent
    yield client, db_session, agent, fake_llm, ticket, customer


def test_intent_classification_mocked(ai_client):
    _, db, agent, fake_llm, ticket, _ = ai_client
    fake_llm.responses = [{"intent": "refund_request", "confidence": 0.9,
                           "summary": "refund", "requires_additional_info": False,
                           "needs_human_agent": False}]
    result = agent.classify_intent("I want a refund for my order")
    assert result.intent == "refund_request"
    assert 0 <= result.confidence <= 1


def test_intent_fallback_on_llm_failure(ai_client):
    _, db, agent, fake_llm, ticket, _ = ai_client
    fake_llm.responses = [RuntimeError("boom")]
    result = agent.classify_intent("hello")
    assert result.intent == "general_inquiry"
    assert result.needs_human_agent is True


def test_tool_order_lookup(ai_client):
    _, db, _, _, ticket, customer = ai_client
    tools = AITools(db, KnowledgeService(db))
    out = tools.execute("order_lookup", {"order_id": "ORD-1001"})
    assert out["found"] and out["orders"][0]["order_id"] == "ORD-1001"
    missing = tools.execute("order_lookup", {"order_id": "NOPE"})
    assert missing["found"] is False


def test_tool_refund_lookup_missing(ai_client):
    _, db, _, _, ticket, customer = ai_client
    tools = AITools(db, KnowledgeService(db))
    out = tools.execute("refund_lookup", {"refund_id": "REF-9999"})
    assert out["found"] is False


def test_tool_unknown_rejected(ai_client):
    _, db, _, _, ticket, customer = ai_client
    tools = AITools(db, KnowledgeService(db))
    out = tools.execute("drop_table", {})
    assert "error" in out


def test_generate_draft_endpoint(ai_client):
    client, db, agent, fake_llm, ticket, customer = ai_client
    fake_llm.responses = [
        {"intent": "order_status", "confidence": 0.95, "summary": "order status",
         "requires_additional_info": False, "needs_human_agent": False},
        {"tool_calls": [{"name": "order_lookup", "arguments": {"order_id": "ORD-1001"}}]},
        {"tool_calls": []},
        {"reply": "Your order ORD-1001 has shipped; estimated delivery 2026-12-05."},
    ]
    resp = client.post(f"/api/v1/ai/tickets/{ticket.id}/draft")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["draft"]["intent"] == "order_status"
    assert "ORD-1001" in body["draft"]["reply_text"]
    assert body["tool_results"], body
    assert isinstance(body["rag_sources"], list)

    # list drafts
    resp2 = client.get(f"/api/v1/ai/tickets/{ticket.id}/drafts")
    assert resp2.status_code == 200 and len(resp2.json()) == 1

    # patch draft: edit + approve
    draft_id = body["draft"]["id"]
    resp3 = client.patch(f"/api/v1/ai/drafts/{draft_id}", json={"status": "approved"})
    assert resp3.status_code == 200 and resp3.json()["status"] == "approved"
    resp4 = client.patch(f"/api/v1/ai/drafts/{draft_id}", json={"reply_text": "Edited reply."})
    assert resp4.json()["status"] == "edited"


def test_generate_draft_missing_ticket(ai_client):
    client, db, agent, fake_llm, ticket, customer = ai_client
    resp = client.post("/api/v1/ai/tickets/99999/draft")
    assert resp.status_code == 404


def test_llm_failure_during_reply(ai_client):
    _, db, agent, fake_llm, ticket, customer = ai_client
    fake_llm.responses = [
        {"intent": "general_inquiry", "confidence": 0.5, "summary": "unclear",
         "requires_additional_info": True, "needs_human_agent": True},
        RuntimeError("timeout"), RuntimeError("timeout"), RuntimeError("timeout"),
    ]
    draft, meta = agent.generate_draft(ticket.id)
    assert draft.reply_text  # fallback reply used
    assert draft.requires_human is True
