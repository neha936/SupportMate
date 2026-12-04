from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.endpoints.gmail import gmail_oauth_callback
from app.api.v1.router import api_router
from app.config import settings
from app.core.exceptions import register_exception_handlers
from app.database.database import init_db
from app.dependencies import get_gmail_sync_service
from app.schemas.gmail_schema import GmailCallbackResponse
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
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            origin.strip()
            for origin in settings.cors_origins.split(",")
            if origin.strip()
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/auth/google/callback", response_model=GmailCallbackResponse, tags=["Gmail"])
    def google_oauth_callback_alias(
        code: str | None = Query(default=None),
        error: str | None = Query(default=None),
        service: GmailSyncService = Depends(get_gmail_sync_service),
    ) -> GmailCallbackResponse:
        return gmail_oauth_callback(code=code, error=error, service=service)

    @application.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
