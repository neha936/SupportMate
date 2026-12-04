from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.integrations.gmail_client import GmailClient
from app.services.customer_service import CustomerService
from app.services.gmail_sync_service import GmailSyncService
from app.services.knowledge_service import KnowledgeService
from app.services.message_service import MessageService
from app.services.ticket_service import TicketService


def get_db_session() -> Generator[Session, None, None]:
    """Dependency wrapper yielding a SQLAlchemy database session."""
    yield from get_db()


def get_customer_service(db: Session = Depends(get_db_session)) -> CustomerService:
    return CustomerService(db)


def get_ticket_service(db: Session = Depends(get_db_session)) -> TicketService:
    return TicketService(db)


def get_gmail_client() -> GmailClient:
    return GmailClient()


def get_message_service(
    db: Session = Depends(get_db_session),
    gmail_client: GmailClient = Depends(get_gmail_client),
) -> MessageService:
    return MessageService(db, gmail_client=gmail_client)


def get_gmail_sync_service(
    db: Session = Depends(get_db_session),
    gmail_client: GmailClient = Depends(get_gmail_client),
) -> GmailSyncService:
    return GmailSyncService(db=db, gmail_client=gmail_client)


def get_knowledge_service(db: Session = Depends(get_db_session)) -> KnowledgeService:
    return KnowledgeService(db)
