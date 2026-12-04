import json
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    Customer,
    Message,
    MockOrder,
    MockRefund,
    Ticket,
)
from app.services.knowledge_service import KnowledgeService

SEED_ORDERS = [
    ("ORD-1001", "customer@example.com", "shipped", "2026-11-20", "2026-12-05"),
    ("ORD-1002", "customer@example.com", "processing", "2026-12-01", "2026-12-15"),
    ("ORD-2001", "jane@example.com", "delivered", "2026-11-01", "2026-11-10"),
]
SEED_REFUNDS = [
    ("REF-3001", "ORD-1001", "customer@example.com", "approved", 49.99),
    ("REF-3002", "ORD-2001", "jane@example.com", "pending", 19.99),
]


def seed_mock_data(db: Session) -> None:
    """Idempotently seed mock orders/refunds for development."""
    if db.scalar(select(MockOrder).limit(1)):
        return
    for order_id, email, status, odate, eta in SEED_ORDERS:
        db.add(MockOrder(order_id=order_id, customer_email=email, status=status,
                         order_date=odate, estimated_delivery=eta))
    for rid, oid, email, status, amount in SEED_REFUNDS:
        db.add(MockRefund(refund_id=rid, order_id=oid, customer_email=email,
                          status=status, amount=amount))
    db.commit()


# ---------------- Pydantic tool input schemas ----------------

class CustomerLookupInput(BaseModel):
    customer_id: int | None = None
    email: str | None = None


class TicketLookupInput(BaseModel):
    ticket_id: int


class OrderLookupInput(BaseModel):
    order_id: str | None = None
    customer_email: str | None = None


class RefundLookupInput(BaseModel):
    refund_id: str | None = None
    order_id: str | None = None


class PolicyRetrievalInput(BaseModel):
    question: str
    top_k: int = Field(default=3, ge=1, le=10)


TOOL_DEFINITIONS = [
    {
        "name": "customer_lookup",
        "description": "Look up a customer's details by customer_id or email.",
        "parameters": CustomerLookupInput.model_json_schema(),
    },
    {
        "name": "ticket_lookup",
        "description": "Look up a support ticket and its conversation history by ticket_id.",
        "parameters": TicketLookupInput.model_json_schema(),
    },
    {
        "name": "order_lookup",
        "description": "Look up a mock order by order_id or customer_email. Returns order status, date, estimated delivery.",
        "parameters": OrderLookupInput.model_json_schema(),
    },
    {
        "name": "refund_lookup",
        "description": "Look up mock refund status by refund_id or order_id. Read-only; never initiates a refund.",
        "parameters": RefundLookupInput.model_json_schema(),
    },
    {
        "name": "policy_retrieval",
        "description": "Retrieve relevant company policy chunks from the knowledge base for a question.",
        "parameters": PolicyRetrievalInput.model_json_schema(),
    },
]


class AITools:
    """Controlled, backend-only tool registry. No arbitrary code/SQL execution."""

    def __init__(self, db: Session, knowledge_service: KnowledgeService) -> None:
        self.db = db
        self.knowledge = knowledge_service
        seed_mock_data(db)

    def execute(self, name: str, arguments: dict) -> dict:
        if name == "customer_lookup":
            return self._customer_lookup(CustomerLookupInput(**arguments))
        if name == "ticket_lookup":
            return self._ticket_lookup(TicketLookupInput(**arguments))
        if name == "order_lookup":
            return self._order_lookup(OrderLookupInput(**arguments))
        if name == "refund_lookup":
            return self._refund_lookup(RefundLookupInput(**arguments))
        if name == "policy_retrieval":
            return self._policy_retrieval(PolicyRetrievalInput(**arguments))
        return {"error": f"Unknown tool: {name}"}

    def _customer_lookup(self, inp: CustomerLookupInput) -> dict:
        if inp.customer_id:
            c = self.db.get(Customer, inp.customer_id)
        elif inp.email:
            c = self.db.scalar(select(Customer).where(Customer.email == inp.email))
        else:
            return {"error": "Provide customer_id or email."}
        if not c:
            return {"found": False, "message": "Customer not found."}
        return {"found": True, "customer": {
            "id": c.id, "name": c.name, "email": c.email, "phone": c.phone}}

    def _ticket_lookup(self, inp: TicketLookupInput) -> dict:
        t = self.db.get(Ticket, inp.ticket_id)
        if not t:
            return {"found": False, "message": "Ticket not found."}
        messages = list(self.db.scalars(
            select(Message).where(Message.ticket_id == t.id).order_by(Message.created_at)
        ).all())
        return {"found": True, "ticket": {
            "id": t.id, "subject": t.subject, "status": t.status.value if hasattr(t.status, "value") else str(t.status),
            "priority": t.priority.value if hasattr(t.priority, "value") else str(t.priority),
            "customer_id": t.customer_id,
            "messages": [{"sender": m.sender_type.value if hasattr(m.sender_type, "value") else str(m.sender_type),
                          "content": m.body} for m in messages[-10:]],
        }}

    def _order_lookup(self, inp: OrderLookupInput) -> dict:
        q = select(MockOrder)
        if inp.order_id:
            q = q.where(MockOrder.order_id == inp.order_id)
        elif inp.customer_email:
            q = q.where(MockOrder.customer_email == inp.customer_email)
        else:
            return {"error": "Provide order_id or customer_email."}
        orders = list(self.db.scalars(q.limit(10)).all())
        if not orders:
            return {"found": False, "message": "No orders found."}
        return {"found": True, "orders": [{
            "order_id": o.order_id, "status": o.status, "order_date": o.order_date,
            "estimated_delivery": o.estimated_delivery} for o in orders]}

    def _refund_lookup(self, inp: RefundLookupInput) -> dict:
        q = select(MockRefund)
        if inp.refund_id:
            q = q.where(MockRefund.refund_id == inp.refund_id)
        elif inp.order_id:
            q = q.where(MockRefund.order_id == inp.order_id)
        else:
            return {"error": "Provide refund_id or order_id."}
        refunds = list(self.db.scalars(q.limit(10)).all())
        if not refunds:
            return {"found": False, "message": "No refunds found."}
        return {"found": True, "refunds": [{
            "refund_id": r.refund_id, "order_id": r.order_id, "status": r.status,
            "amount": r.amount} for r in refunds]}

    def _policy_retrieval(self, inp: PolicyRetrievalInput) -> dict:
        result = self.knowledge.retrieve(question=inp.question, top_k=inp.top_k)
        return {"found": bool(result.results), "message": result.message,
                "chunks": [{"filename": c.filename, "page_number": c.page_number,
                            "text": c.text, "score": c.score} for c in result.results]}


def tools_prompt_section() -> str:
    return "\n".join(
        f"- {t['name']}: {t['description']} Input schema: {json.dumps(t['parameters'])}"
        for t in TOOL_DEFINITIONS
    )
