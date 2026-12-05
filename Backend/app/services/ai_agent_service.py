import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import NotFoundError
from app.database.models import AIDraft, AIDraftStatus, Ticket
from app.database.repositories.knowledge_repository import KnowledgeRepository  # noqa: F401
from app.integrations.llm_client import LLMError, GeminiLLMClient
from app.schemas.ai_schema import IntentClassification
from app.services.ai_tools import AITools, tools_prompt_section
from app.services.knowledge_service import KnowledgeService

logger = logging.getLogger(__name__)

INTENTS = [
    "order_status", "shipping_delivery", "refund_request", "return_request",
    "payment_issue", "product_question", "account_issue", "general_inquiry", "complaint",
]

SYSTEM_PROMPT = (
    "You are SupportMate AI, a careful customer-support drafting assistant. "
    "You help human support agents draft replies. You never send replies. "
    "Rules: answer only what is supported by retrieved policy or tool results; "
    "never invent order, payment, refund, or policy facts; never promise refunds, "
    "delivery dates, or resolutions without evidence; ask a clarifying question "
    "when information is missing; recommend human review when unsure."
)


class AIAgentService:
    """Modular pipeline: intent -> RAG -> controlled tool calls -> grounded draft."""

    def __init__(self, db: Session, llm: GeminiLLMClient | None = None,
                 knowledge: KnowledgeService | None = None) -> None:
        self.db = db
        self.llm = llm or GeminiLLMClient()
        self.knowledge = knowledge or KnowledgeService(db)
        self.tools = AITools(db, self.knowledge)

    # ---------------- intent ----------------
    def classify_intent(self, message: str) -> IntentClassification:
        prompt = (
            "Classify this customer support message into exactly one intent: "
            + ", ".join(INTENTS) + ".\n"
            "Return JSON: {intent, confidence (0-1), summary (<=25 words), "
            "requires_additional_info (bool), needs_human_agent (bool)}.\n\n"
            f"Message: {message[:2000]}"
        )
        try:
            data = self.llm.generate_json(prompt, system_instruction=SYSTEM_PROMPT)
            if data.get("intent") not in INTENTS:
                data["intent"] = "general_inquiry"
            result = IntentClassification(**data)
        except Exception as exc:
            logger.warning("Intent classification failed: %s", exc)
            result = IntentClassification(
                intent="general_inquiry", confidence=0.0,
                summary="Classification failed; treated as general inquiry.",
                needs_human_agent=True,
            )
        if result.confidence < settings.ai_confidence_threshold:
            result.needs_human_agent = True
        return result

    # ---------------- draft pipeline ----------------
    def generate_draft(self, ticket_id: int) -> tuple[AIDraft, dict]:
        ticket = self.db.get(Ticket, ticket_id)
        if ticket is None:
            raise NotFoundError("Ticket not found.")
        customer = ticket.customer
        history = self._history(ticket)
        latest = self._latest_customer_message(ticket) or ""
        # Build a query from subject + recent customer messages so vague
        # follow-ups still resolve to the original question for RAG/intent.
        query = self._build_query(ticket, latest)

        intent = self.classify_intent(query)

        # RAG retrieval (untrusted reference data) — degrade gracefully if the
        # vector store/embeddings are unavailable (e.g. empty ephemeral disk).
        try:
            rag = self.knowledge.retrieve(question=query or ticket.subject,
                                          top_k=settings.rag_top_k)
            rag_chunks = rag.results
        except Exception as exc:
            logger.warning("RAG retrieval failed; continuing without KB context: %s", exc)
            rag_chunks = []
        sources = [{"filename": r.filename, "page_number": r.page_number,
                    "chunk_id": r.chunk_id, "score": r.score} for r in rag_chunks]

        # Controlled tool-calling loop (max iterations, whitelisted tools only)
        tool_results: list[dict] = []
        tool_log: list[dict] = []
        for _ in range(settings.ai_max_tool_iterations):
            calls = self._plan_tool_calls(latest, intent, tool_log)
            if not calls:
                break
            for call in calls:
                try:
                    output = self.tools.execute(call["name"], call.get("arguments", {}))
                except Exception as exc:
                    output = {"error": f"Tool {call['name']} failed: {exc}"}
                entry = {"tool": call["name"], "arguments": call.get("arguments", {}),
                         "result": output}
                tool_results.append(entry)
                tool_log.append(entry)

        reply = self._generate_reply(ticket, customer, history, latest, intent,
                                     rag_chunks, tool_results)
        draft = AIDraft(
            ticket_id=ticket_id,
            reply_text=reply,
            intent=intent.intent,
            intent_confidence=intent.confidence,
            summary=intent.summary,
            sources=json.dumps(sources),
            tool_summary=json.dumps([
                {"tool": e["tool"], "ok": "error" not in str(e["result"])}
                for e in tool_results]),
            requires_human=intent.needs_human_agent,
            status=AIDraftStatus.PENDING_REVIEW,
        )
        self.db.add(draft)
        self.db.commit()
        self.db.refresh(draft)
        meta = {"intent": intent, "sources": sources, "tool_results": tool_results}
        return draft, meta

    def regenerate(self, draft_id: int) -> tuple[AIDraft, dict]:
        draft = self.db.get(AIDraft, draft_id)
        if draft is None:
            raise NotFoundError("Draft not found.")
        return self.generate_draft(draft.ticket_id)

    # ---------------- helpers ----------------
    def _history(self, ticket: Ticket) -> list[dict]:
        return [{"sender": m.sender_type.value if hasattr(m.sender_type, "value") else str(m.sender_type),
                 "content": m.body} for m in ticket.messages[-10:]]

    def _latest_customer_message(self, ticket: Ticket) -> str:
        for m in reversed(ticket.messages):
            st = m.sender_type.value if hasattr(m.sender_type, "value") else str(m.sender_type)
            if st == "customer":
                return m.body
        return ""

    def _build_query(self, ticket: Ticket, latest: str) -> str:
        """Combine subject + recent customer messages into a retrieval query
        so follow-ups like 'still waiting' resolve to the original question."""
        parts = [ticket.subject or ""]
        customer_msgs = [
            m.body for m in ticket.messages[-6:]
            if (m.sender_type.value if hasattr(m.sender_type, "value") else str(m.sender_type)) == "customer"
        ]
        parts.extend(customer_msgs[-3:])
        if latest and latest not in parts:
            parts.append(latest)
        return "\n".join(p for p in parts if p).strip()[:3000]

    def _plan_tool_calls(self, message: str, intent: IntentClassification,
                         prior: list[dict]) -> list[dict]:
        """Ask the LLM (JSON) which whitelisted tools to call; safe by construction."""
        prompt = (
            "You may request tool calls to gather facts. Available tools:\n"
            + tools_prompt_section() + "\n\n"
            "Return JSON: {\"tool_calls\": [{\"name\": \"<tool>\", \"arguments\": {...}}]}. "
            "Return an empty list if no tool is needed. Do not invent arguments; "
            "use only facts present in the context.\n\n"
            f"Intent: {intent.intent}\nLatest message: {message[:1500]}\n"
            f"Prior tool results: {json.dumps(prior)[:1500]}"
        )
        try:
            data = self.llm.generate_json(prompt, system_instruction=SYSTEM_PROMPT)
        except Exception as exc:
            logger.warning("Tool-call planning failed: %s", exc)
            return []
        calls = data.get("tool_calls") or []
        valid = {"customer_lookup", "ticket_lookup", "order_lookup",
                 "refund_lookup", "policy_retrieval"}
        return [c for c in calls if isinstance(c, dict) and c.get("name") in valid][:2]

    def _generate_reply(self, ticket, customer, history, latest, intent,
                        rag_chunks, tool_results) -> str:
        context = {
            "ticket_subject": ticket.subject,
            "customer_name": customer.name if customer else "Customer",
            "intent": intent.intent,
            "intent_summary": intent.summary,
            "requires_additional_info": intent.requires_additional_info,
            "needs_human_agent": intent.needs_human_agent,
            "latest_message": latest[:2000],
            "conversation": history[-6:],
            "policy_chunks": [{"source": c.filename, "page": c.page_number,
                               "text": c.text[:800]} for c in rag_chunks[:5]],
            "tool_results": [{"tool": e["tool"], "result": e["result"]}
                             for e in tool_results],
        }
        prompt = (
            "Draft a polite, concise customer-support reply (max ~180 words). "
            "Ground every claim in policy_chunks or tool_results; if they lack "
            "support, say the information needs human verification. Ask a "
            "clarifying question if required details are missing. Do not claim "
            "any action was completed. Do not append review notes, disclaimers "
            "about human review, or meta-commentary — output only the reply "
            "text addressed to the customer.\n\n"
            "Reply with JSON: {\"reply\": \"<draft text>\"}.\n\n"
            + json.dumps(context, default=str)[:12000]
        )
        try:
            data = self.llm.generate_json(prompt, system_instruction=SYSTEM_PROMPT)
            reply = (data.get("reply") or "").strip()
        except Exception as exc:
            logger.warning("Reply generation failed: %s", exc)
            reply = ""
        if not reply:
            topic = (intent.summary or ticket.subject or "your request").strip()
            reply = (
                f"Thank you for reaching out about {topic}. I've reviewed your "
                "request and our team will follow up shortly. If you can share "
                "any additional details (such as an order or ticket reference), "
                "that will help us assist you faster."
            )
        return reply
