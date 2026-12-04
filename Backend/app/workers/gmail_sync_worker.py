import asyncio
import logging

from app.config import settings
from app.database.database import SessionLocal
from app.database.repositories.gmail_repository import GmailRepository
from app.integrations.gmail_client import GmailClient
from app.services.gmail_sync_service import GmailSyncService, is_sync_in_progress

logger = logging.getLogger(__name__)


class GmailSyncWorker:
    """Lightweight polling worker that periodically syncs Gmail in the background."""

    def __init__(self, interval_seconds: int | None = None) -> None:
        self.interval_seconds = max(
            5,
            interval_seconds if interval_seconds is not None else settings.gmail_sync_interval_seconds,
        )
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        """Start the background polling task if it is not already running."""
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run_loop(), name="gmail-sync-worker")

    async def stop(self) -> None:
        """Signal the worker to stop and wait cleanly for completion."""
        self._stop_event.set()
        if self._task is not None:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            finally:
                self._task = None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.interval_seconds)
                break
            except asyncio.TimeoutError:
                pass

            await asyncio.to_thread(self.run_once)

    def run_once(self) -> None:
        """Execute a single background sync pass safely without crashing the app."""
        if is_sync_in_progress():
            logger.debug("Skipping background Gmail sync because another sync is in progress.")
            return

        db = SessionLocal()
        try:
            gmail_client = GmailClient()
            gmail_repo = GmailRepository(db)
            connection = gmail_repo.get_connection()

            if not connection or not connection.is_connected or not gmail_client.has_credentials():
                return

            service = GmailSyncService(db=db, gmail_client=gmail_client)
            result = service.sync_emails(trigger_type="background")
            logger.info(
                "Background Gmail sync finished: fetched=%s created=%s added=%s skipped=%s",
                result.emails_fetched,
                result.tickets_created,
                result.messages_added,
                result.duplicates_skipped,
            )
        except Exception as exc:
            logger.warning("Background Gmail sync failed: %s", exc)
        finally:
            db.close()
