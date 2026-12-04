from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.v1.router import api_router
from app.config import settings
from app.core.exceptions import register_exception_handlers
from app.database.database import init_db
from app.dependencies import get_gmail_sync_service
from app.services.gmail_sync_service import GmailSyncService
from app.workers.gmail_sync_worker import GmailSyncWorker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize application resources and optional background workers."""
    init_db()
    worker: GmailSyncWorker | None = None
    if settings.gmail_background_sync_enabled:
        worker = GmailSyncWorker()
        worker.start()
    try:
        yield
    finally:
        if worker is not None:
            await worker.stop()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    # Allowed origins: CORS_ORIGINS + EXTRA_CORS_ORIGINS + FRONTEND_URL origin,
    # so the deployed frontend is always permitted regardless of env overrides.
    cors_origins = {
        origin.strip()
        for origin in (settings.cors_origins + "," + settings.extra_cors_origins).split(",")
        if origin.strip()
    }
    frontend_origin = urlparse(settings.frontend_url)._replace(path="", params="", query="", fragment="").geturl().rstrip("/")
    if frontend_origin:
        cors_origins.add(frontend_origin)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _frontend_redirect(params: str) -> RedirectResponse:
        base = settings.frontend_url.rstrip("/")
        return RedirectResponse(url=f"{base}/gmail{params}", status_code=302)

    @application.get("/auth/google/callback", tags=["Gmail"])
    def google_oauth_callback_alias(
        code: str | None = Query(default=None),
        error: str | None = Query(default=None),
        service: GmailSyncService = Depends(get_gmail_sync_service),
    ) -> RedirectResponse:
        """Browser-facing OAuth callback: exchanges the code then redirects to the frontend."""
        if error:
            return _frontend_redirect(f"?gmail_error={error}")
        if not code:
            return _frontend_redirect("?gmail_error=missing_code")
        try:
            service.handle_oauth_callback(code=code)
        except Exception:
            return _frontend_redirect("?gmail_error=exchange_failed")
        return _frontend_redirect("?gmail_connected=1")

    @application.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
