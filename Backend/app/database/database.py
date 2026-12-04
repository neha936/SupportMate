from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


connect_args = {"check_same_thread": False} if _is_sqlite(settings.database_url) else {}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    echo=False,
)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enable SQLite foreign key constraint enforcement per connection."""
    if _is_sqlite(str(engine.url)):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy 2.0 ORM models."""


def init_db() -> None:
    """Import ORM models, create tables, and apply local SQLite schema additions."""
    import app.database.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _apply_local_sqlite_updates()


def _apply_local_sqlite_updates() -> None:
    """Add Phase 2/6 columns to existing local SQLite tables when upgrading."""
    if not _is_sqlite(str(engine.url)):
        return

    inspector = inspect(engine)
    table_names = inspector.get_table_names()
    with engine.begin() as conn:
        if "messages" in table_names:
            existing_columns = {col["name"] for col in inspector.get_columns("messages")}
            if "gmail_message_id" not in existing_columns:
                conn.execute(text("ALTER TABLE messages ADD COLUMN gmail_message_id VARCHAR(255)"))
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ix_messages_gmail_message_id "
                        "ON messages (gmail_message_id)"
                    )
                )
            if "gmail_thread_id" not in existing_columns:
                conn.execute(text("ALTER TABLE messages ADD COLUMN gmail_thread_id VARCHAR(255)"))
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_messages_gmail_thread_id "
                        "ON messages (gmail_thread_id)"
                    )
                )

        if "ai_drafts" in table_names:
            existing_columns = {col["name"] for col in inspector.get_columns("ai_drafts")}
            new_columns = {
                "approved_at": "DATETIME",
                "rejected_at": "DATETIME",
                "rejection_reason": "TEXT",
                "sent_at": "DATETIME",
                "sent_gmail_message_id": "VARCHAR(255)",
                "send_error": "TEXT",
                "auto_sent": "BOOLEAN DEFAULT 0",
            }
            for column_name, column_type in new_columns.items():
                if column_name not in existing_columns:
                    conn.execute(
                        text(f"ALTER TABLE ai_drafts ADD COLUMN {column_name} {column_type}")
                    )


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
