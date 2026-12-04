import json
from typing import Any

from app.config import settings
from app.core.exceptions import AppException


class LLMError(AppException):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message=message, status_code=status_code)


class GeminiLLMClient:
    """Reusable Gemini client with timeouts, structured JSON output, and error handling."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = settings.google_api_key if api_key is None else api_key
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
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )
        except Exception as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc
        text = getattr(response, "text", None)
        if not text:
            raise LLMError("Gemini returned an empty response.")
        return text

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
