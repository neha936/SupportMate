from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "SupportMate AI"
    app_version: str = "0.1.0"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./supportmate.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Always-allowed production origins (comma-separated), independent of CORS_ORIGINS
    extra_cors_origins: str = "https://support-mate-ruddy.vercel.app"
    frontend_url: str = "http://localhost:5173"

    # Google OAuth & Gmail sync settings
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://127.0.0.1:8000/api/v1/gmail/callback"
    gmail_token_path: str = "./credentials/gmail_token.json"
    gmail_search_query: str = "in:inbox"
    gmail_max_results: int = 20
    gmail_sync_interval_seconds: int = 60
    gmail_background_sync_enabled: bool = True

    # Knowledge Base / RAG settings
    google_api_key: str = ""
    gemini_api_key: str = ""  # alias accepted for GOOGLE_API_KEY
    embedding_model: str = "gemini-embedding-001"
    chromadb_persist_directory: str = "./data/chromadb"
    knowledge_base_upload_directory: str = "./data/knowledge_base"
    max_upload_size_mb: int = 20
    rag_chunk_size: int = 1000
    rag_chunk_overlap: int = 200
    rag_top_k: int = 5
    rag_min_relevance_score: float = 0.0

    # AI Support Agent settings
    gemini_model: str = "gemini-3.5-flash-lite"

    @field_validator("gemini_model", mode="after")
    @classmethod
    def _reject_deprecated_gemini_models(cls, v: str) -> str:
        if "gemini-2.5-flash" in v or "gemini-2.0-flash" in v:
            import logging
            logging.getLogger(__name__).warning(
                "Deprecated GEMINI_MODEL '%s' overridden to 'gemini-3.5-flash-lite'", v)
            return "gemini-3.5-flash-lite"
        return v
    ai_request_timeout_seconds: int = 30
    ai_max_tool_iterations: int = 3
    ai_confidence_threshold: float = 0.6
    ai_auto_analyze_enabled: bool = True
    ai_auto_send_enabled: bool = False
    ai_critical_keywords: str = (
        "urgent,emergency,outage,down,security,breach,hacked,legal,"
        "lawsuit,chargeback,fraud,dispute,refund,billing issue"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
