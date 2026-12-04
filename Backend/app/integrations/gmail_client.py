import base64
import html
import json
import logging
import re
from dataclasses import dataclass
from email.mime.text import MIMEText
from email.utils import parseaddr
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import settings
from app.core.exceptions import GmailAPIError, GmailAuthError

logger = logging.getLogger(__name__)

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


@dataclass
class ParsedGmailMessage:
    """Normalized representation of a message fetched from the Gmail API."""

    message_id: str
    thread_id: str
    subject: str
    sender_name: str
    sender_email: str
    recipient: str | None
    date: str | None
    body: str
    is_unread: bool


class _HTMLTextExtractor(HTMLParser):
    """Lightweight HTML-to-text converter using Python's standard library."""

    _BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
    _IGNORED_TAGS = {"script", "style", "head"}

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._ignore_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in self._IGNORED_TAGS:
            self._ignore_depth += 1
        elif self._ignore_depth == 0 and tag_lower in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in self._IGNORED_TAGS and self._ignore_depth > 0:
            self._ignore_depth -= 1
        elif self._ignore_depth == 0 and tag_lower in {"p", "div", "li", "tr"}:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignore_depth == 0:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = html.unescape("".join(self._parts))
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in raw.splitlines()]
        cleaned = "\n".join(line for line in lines if line)
        return cleaned.strip()


def decode_base64url(data: str | None) -> str:
    """Decode Gmail base64url-encoded body data safely."""
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    try:
        raw_bytes = base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception:
        return ""
    return raw_bytes.decode("utf-8", errors="replace")


def html_to_text(html_content: str) -> str:
    """Convert an HTML email body into clean plain text."""
    if not html_content:
        return ""
    extractor = _HTMLTextExtractor()
    extractor.feed(html_content)
    extractor.close()
    return extractor.get_text()


def parse_sender(from_header: str | None) -> tuple[str, str]:
    """Extract (display_name, normalized_email) from a From header."""
    display_name, email_address = parseaddr(from_header or "")
    normalized_email = email_address.strip().lower()
    cleaned_name = display_name.strip().strip('"').strip("'")
    if not cleaned_name and normalized_email:
        cleaned_name = normalized_email.split("@", 1)[0]
    if not cleaned_name:
        cleaned_name = "Unknown Sender"
    return cleaned_name, normalized_email


def _collect_bodies(payload: dict[str, Any], plain_parts: list[str], html_parts: list[str]) -> None:
    """Recursively collect text/plain and text/html parts from a Gmail message payload."""
    if not payload:
        return

    mime_type = (payload.get("mimeType") or "").lower()
    body_data = (payload.get("body") or {}).get("data")

    if mime_type == "text/plain" and body_data:
        decoded = decode_base64url(body_data).strip()
        if decoded:
            plain_parts.append(decoded)
    elif mime_type == "text/html" and body_data:
        decoded = decode_base64url(body_data).strip()
        if decoded:
            html_parts.append(decoded)
    elif not mime_type.startswith("multipart/") and body_data and not payload.get("parts"):
        decoded = decode_base64url(body_data).strip()
        if decoded:
            plain_parts.append(decoded)

    for part in payload.get("parts") or []:
        _collect_bodies(part, plain_parts, html_parts)


def extract_email_body(payload: dict[str, Any], snippet: str = "") -> str:
    """Extract the best plain-text representation of a Gmail message body."""
    plain_parts: list[str] = []
    html_parts: list[str] = []
    _collect_bodies(payload, plain_parts, html_parts)

    if plain_parts:
        return "\n\n".join(plain_parts).strip()

    if html_parts:
        extracted_html = "\n\n".join(html_to_text(part) for part in html_parts).strip()
        if extracted_html:
            return extracted_html

    fallback = html.unescape(snippet or "").strip()
    return fallback or "(No content)"


def parse_gmail_message(raw_message: dict[str, Any]) -> ParsedGmailMessage:
    """Parse a raw Gmail API message resource into a ParsedGmailMessage."""
    payload = raw_message.get("payload") or {}
    headers_list = payload.get("headers") or []
    headers = {
        str(item.get("name", "")).lower(): str(item.get("value", ""))
        for item in headers_list
        if item.get("name")
    }

    sender_name, sender_email = parse_sender(headers.get("from"))
    subject = (headers.get("subject") or "").strip() or "(No Subject)"
    recipient = (headers.get("to") or "").strip() or None
    date_header = (headers.get("date") or "").strip() or None
    body = extract_email_body(payload, snippet=raw_message.get("snippet") or "")
    label_ids = raw_message.get("labelIds") or []

    return ParsedGmailMessage(
        message_id=str(raw_message.get("id") or ""),
        thread_id=str(raw_message.get("threadId") or raw_message.get("id") or ""),
        subject=subject,
        sender_name=sender_name,
        sender_email=sender_email,
        recipient=recipient,
        date=date_header,
        body=body,
        is_unread="UNREAD" in label_ids,
    )


class GmailClient:
    """Wrapper around Google OAuth 2.0 and the Gmail REST API."""

    def __init__(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        redirect_uri: str | None = None,
        token_path: str | Path | None = None,
    ) -> None:
        self.client_id = settings.google_client_id if client_id is None else client_id
        self.client_secret = (
            settings.google_client_secret if client_secret is None else client_secret
        )
        self.redirect_uri = settings.google_redirect_uri if redirect_uri is None else redirect_uri
        self.token_path = Path(settings.gmail_token_path if token_path is None else token_path)

    def _build_client_config(self) -> dict[str, Any]:
        if not self.client_id or not self.client_secret:
            raise GmailAuthError(
                "Google OAuth client credentials are not configured. "
                "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env."
            )
        return {
            "web": {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [self.redirect_uri],
            }
        }

    @property
    def _code_verifier_path(self) -> Path:
        return self.token_path.with_name("gmail_oauth_verifier.json")

    def _save_code_verifier(self, code_verifier: str | None) -> None:
        if not code_verifier:
            return
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self._code_verifier_path.write_text(
            json.dumps({"code_verifier": code_verifier}), encoding="utf-8"
        )

    def _load_code_verifier(self) -> str | None:
        path = self._code_verifier_path
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        verifier = data.get("code_verifier")
        return verifier if isinstance(verifier, str) and verifier else None

    def _clear_code_verifier(self) -> None:
        path = self._code_verifier_path
        if path.is_file():
            path.unlink()

    def get_authorization_url(self) -> tuple[str, str]:
        """Generate a Google OAuth 2.0 authorization URL and CSRF state."""
        flow = Flow.from_client_config(
            self._build_client_config(),
            scopes=GMAIL_SCOPES,
            redirect_uri=self.redirect_uri,
        )
        auth_url, state = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )
        self._save_code_verifier(flow.code_verifier)
        return auth_url, state

    def exchange_code_for_credentials(self, code: str) -> dict[str, str | None]:
        """Exchange an OAuth callback code for tokens, save them, and fetch user email."""
        if not code:
            raise GmailAuthError("Authorization code is required.")

        code_verifier = self._load_code_verifier()
        if not code_verifier:
            raise GmailAuthError(
                "OAuth session is missing or expired. Please start the Gmail "
                "connection again from the authorization URL."
            )

        flow = Flow.from_client_config(
            self._build_client_config(),
            scopes=GMAIL_SCOPES,
            redirect_uri=self.redirect_uri,
            code_verifier=code_verifier,
        )
        try:
            flow.fetch_token(code=code)
        except Exception as exc:
            raise GmailAuthError(f"Failed to exchange Google authorization code: {exc}") from exc
        finally:
            self._clear_code_verifier()

        creds = flow.credentials
        self.save_credentials(creds)

        email_address = self.get_account_email(creds)
        return {"email": email_address}

    def save_credentials(self, creds: Credentials) -> None:
        """Persist OAuth credentials to a local JSON file outside the database."""
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(creds.to_json(), encoding="utf-8")

    def has_credentials(self) -> bool:
        """Return True if a stored OAuth token file exists."""
        return self.token_path.is_file()

    def get_granted_scopes(self) -> list[str]:
        """Return the OAuth scopes stored on the current token (empty if none)."""
        if not self.token_path.is_file():
            return []
        try:
            data = json.loads(self.token_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        scopes = data.get("scopes") or data.get("scope") or []
        if isinstance(scopes, str):
            scopes = scopes.split()
        return [str(s) for s in scopes] if isinstance(scopes, list) else []

    def delete_credentials(self) -> None:
        """Remove stored OAuth credentials on disconnect."""
        if self.token_path.is_file():
            self.token_path.unlink()
        self._clear_code_verifier()

    def load_credentials(self) -> Credentials | None:
        """Load stored OAuth credentials and refresh them if expired."""
        if not self.token_path.is_file():
            return None

        try:
            creds = Credentials.from_authorized_user_file(str(self.token_path), GMAIL_SCOPES)
        except Exception as exc:
            raise GmailAuthError(f"Stored Gmail credentials are invalid: {exc}") from exc

        if creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                self.save_credentials(creds)
            except RefreshError as exc:
                raise GmailAuthError(
                    "Gmail credentials expired or were revoked. Please reconnect Gmail."
                ) from exc
            except Exception as exc:
                raise GmailAPIError(f"Failed to refresh Gmail credentials: {exc}") from exc

        if not creds.valid:
            raise GmailAuthError("Gmail credentials are invalid or expired. Please reconnect Gmail.")

        return creds

    def _build_service(self, creds: Credentials):
        return build("gmail", "v1", credentials=creds, cache_discovery=False)

    def get_account_email(self, creds: Credentials | None = None) -> str | None:
        """Fetch the connected Gmail account email address."""
        active_creds = creds or self.load_credentials()
        if active_creds is None:
            return None
        try:
            service = self._build_service(active_creds)
            profile = service.users().getProfile(userId="me").execute()
            email_addr = profile.get("emailAddress")
            return email_addr.lower() if email_addr else None
        except HttpError as exc:
            self._handle_http_error(exc)
        except RefreshError as exc:
            raise GmailAuthError(
                "Gmail credentials expired or were revoked. Please reconnect Gmail."
            ) from exc
        except Exception as exc:
            raise GmailAPIError(f"Failed to retrieve Gmail profile: {exc}") from exc

    def fetch_messages(
        self,
        query: str = "in:inbox",
        max_results: int = 20,
    ) -> list[ParsedGmailMessage]:
        """Fetch and parse emails matching the given Gmail search query."""
        creds = self.load_credentials()
        if creds is None:
            raise GmailAuthError("Gmail is not connected. Authorize Gmail before syncing.")

        try:
            service = self._build_service(creds)
            list_response = (
                service.users()
                .messages()
                .list(userId="me", q=query, maxResults=max_results)
                .execute()
            )
            message_refs = list_response.get("messages") or []
            parsed_messages: list[ParsedGmailMessage] = []

            for ref in message_refs:
                msg_id = ref.get("id")
                if not msg_id:
                    continue
                raw_msg = (
                    service.users()
                    .messages()
                    .get(userId="me", id=msg_id, format="full")
                    .execute()
                )
                parsed_messages.append(parse_gmail_message(raw_msg))

            return parsed_messages
        except GmailAuthError:
            raise
        except HttpError as exc:
            self._handle_http_error(exc)
        except RefreshError as exc:
            raise GmailAuthError(
                "Gmail credentials expired or were revoked. Please reconnect Gmail."
            ) from exc
        except Exception as exc:
            raise GmailAPIError(f"Failed to fetch emails from Gmail: {exc}") from exc

    def send_reply(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        thread_id: str,
        in_reply_to: str | None = None,
        references: str | None = None,
    ) -> dict[str, str]:
        """Send a reply email inside an existing Gmail thread.

        Returns {"id": <gmail message id>, "threadId": <gmail thread id>}.
        """
        creds = self.load_credentials()
        if creds is None:
            raise GmailAuthError("Gmail is not connected. Authorize Gmail before sending.")
        if not to_email or "@" not in to_email:
            raise GmailAPIError("A valid recipient email address is required.")
        if not (body_text or "").strip():
            raise GmailAPIError("Reply body cannot be empty.")

        reply_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        message = MIMEText(body_text, "plain", "utf-8")
        message["to"] = to_email
        message["subject"] = reply_subject
        if in_reply_to:
            message["In-Reply-To"] = in_reply_to
        if references:
            message["References"] = references

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
        body: dict[str, Any] = {"raw": raw}
        if thread_id:
            body["threadId"] = thread_id

        try:
            service = self._build_service(creds)
            sent = (
                service.users()
                .messages()
                .send(userId="me", body=body)
                .execute()
            )
        except GmailAuthError:
            raise
        except HttpError as exc:
            self._handle_http_error(exc)
        except RefreshError as exc:
            raise GmailAuthError(
                "Gmail credentials expired or were revoked. Please reconnect Gmail."
            ) from exc
        except Exception as exc:
            raise GmailAPIError(f"Failed to send Gmail reply: {exc}") from exc

        return {
            "id": sent.get("id", ""),
            "threadId": sent.get("threadId", thread_id),
        }

    @staticmethod
    def _extract_google_error_detail(exc: HttpError) -> str | None:
        """Extract the machine-readable reason/message from a Google API error body."""
        try:
            raw = exc.content.decode("utf-8") if exc.content else ""
            payload = json.loads(raw) if raw else {}
        except Exception:
            return None
        error_obj = payload.get("error") or {}
        errors = error_obj.get("errors") or []
        reason = errors[0].get("reason") if errors and isinstance(errors, list) else None
        message = error_obj.get("message")
        parts = [p for p in (reason, message) if p]
        return " — ".join(str(p) for p in parts) or None

    def _handle_http_error(self, exc: HttpError) -> None:
        status_code = getattr(getattr(exc, "resp", None), "status", None)
        detail = self._extract_google_error_detail(exc)
        if status_code in {401, 403}:
            message = f"Gmail API authorization failed (HTTP {status_code})"
            if detail:
                message += f": {detail}"
            message += ". Please reconnect Gmail."
            logger.warning("Gmail API auth failure: %s", message)
            raise GmailAuthError(message) from exc
        message = f"Gmail API error (HTTP {status_code or 'unknown'})"
        if detail:
            message += f": {detail}"
        logger.error("%s: %s", message, exc)
        raise GmailAPIError(message) from exc