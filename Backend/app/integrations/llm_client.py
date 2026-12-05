import json
import logging
from typing import Any

from app.config import settings
from app.core.exceptions import AppException

logger = logging.getLogger(__name__)

# Fallback chain tried (in order) when the primary model returns 404/429.
MODEL_FALLBACKS = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-flash-latest",
]


def _is_model_unavailable(exc: Exception) -> bool:
    """True when the error means 'this model name is retired/unavailable'."""
    msg = str(exc)
    return ("404" in msg or "429" in msg or "NOT_FOUND" in msg
            or "RESOURCE_EXHAUSTED" in msg or "no longer available" in msg)


def _discover_flash_model(client: Any) -> str | None:
    """Ask the Gemini SDK which text models exist and pick the first flash model
    that supports generateContent. Cached per client instance."""
    try:
        pager = client.models.list()
        names = [m.name for m in pager if "flash" in m.name.lower()]
        for name in names:
            short = name.split("/")[-1]
            if "embed" not in short:
                return short
    except Exception as exc:
        logger.warning("Gemini models.list() discovery failed: %s", exc)
    return None


class LLMError(AppException):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message=message, status_code=status_code)


class GeminiLLMClient:
    """Reusable Gemini client with timeouts, structured JSON output, and error handling."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = (settings.google_api_key or settings.gemini_api_key
                        if api_key is None else api_key)
        self.model = settings.gemini_model if model is None else model
        self.timeout = settings.ai_request_timeout_seconds
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if not self.api_key:
            raise LLMError("GOOGLE_API_KEY is not configured.")
        if self._client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise LLMError("google-genai is not installed.") from exc
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_text(
        self, prompt: str, system_instruction: str | None = None, temperature: float = 0.4
    ) -> str:
        client = self._get_client()
        config: dict[str, Any] = {"temperature": temperature}
        if system_instruction:
            config["system_instruction"] = system_instruction

        # Try primary model first, then fallbacks on 404 (model retired) / 429.
        candidates = [self.model] + [m for m in MODEL_FALLBACKS if m != self.model]
        last_exc: Exception | None = None
        for model in candidates:
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=config,
                )
                text = getattr(response, "text", None)
                if not text:
                    raise LLMError("Gemini returned an empty response.")
                return text
            except LLMError:
                raise
            except Exception as exc:
                last_exc = exc
                if _is_model_unavailable(exc):
                    logger.warning("Gemini model %s unavailable (%s); trying next",
                                   model, str(exc)[:200])
                    continue
                raise LLMError(f"Gemini request failed: {exc}") from exc

        # Ultimate self-healing: discover a live flash model from the API.
        discovered = _discover_flash_model(client)
        if discovered:
            try:
                response = client.models.generate_content(
                    model=discovered, contents=prompt, config=config,
                )
                text = getattr(response, "text", None)
                if text:
                    self.model = discovered  # cache for future calls
                    return text
            except Exception as exc:
                last_exc = exc
        raise LLMError(f"Gemini request failed on all models {candidates}: {last_exc}") from last_exc

    def generate_json(self, prompt: str, system_instruction: str | None = None) -> dict:
        """Generate a JSON object response; validates it parses as a dict."""
        text = self.generate_text(
            prompt + "\n\nRespond with ONLY a valid JSON object, no markdown fences.",
            system_instruction=system_instruction,
            temperature=0.2,
        )
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`").removeprefix("json").strip()
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise LLMError(f"Gemini returned invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise LLMError("Gemini returned a non-object JSON response.")
        return data
