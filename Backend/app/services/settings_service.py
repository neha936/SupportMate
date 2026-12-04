"""Runtime-togglable application settings persisted in the app_settings table."""

from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import AppSetting

AUTO_REPLY_KEY = "ai_auto_send_enabled"


def get_setting(db: Session, key: str) -> str | None:
    row = db.get(AppSetting, key)
    return row.value if row else None


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value)
        db.add(row)
    else:
        row.value = value
    db.commit()


def auto_reply_enabled(db: Session) -> bool:
    """Effective auto-send flag: DB override wins, else env config default."""
    raw = get_setting(db, AUTO_REPLY_KEY)
    if raw is None:
        return settings.ai_auto_send_enabled
    return raw.strip().lower() in ("1", "true", "yes", "on")


def set_auto_reply_enabled(db: Session, enabled: bool) -> bool:
    set_setting(db, AUTO_REPLY_KEY, "true" if enabled else "false")
    return enabled
