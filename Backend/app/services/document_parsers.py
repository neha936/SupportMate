import re
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import AppException, ValidationError


class DocumentProcessingError(AppException):
    """Raised when a document cannot be parsed or contains no usable text."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=422)


@dataclass
class TextSegment:
    """A block of extracted text, optionally tied to a source page number."""

    text: str
    page_number: int | None = None


def clean_text(text: str) -> str:
    """Normalize whitespace and remove empty lines from extracted text."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    collapsed = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return collapsed.strip()


def _extract_pdf(file_path: Path) -> list[TextSegment]:
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz  # noqa: F401 - legacy alias for PyMuPDF < 1.26
    except ImportError as exc:
        raise DocumentProcessingError(
            "PyMuPDF is not installed. Run: pip install PyMuPDF"
        ) from exc
    try:
        document = fitz.open(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(
            "The PDF file is corrupted or unreadable."
        ) from exc
    try:
        segments: list[TextSegment] = []
        for index in range(document.page_count):
            text = clean_text(document.load_page(index).get_text())
            if text:
                segments.append(TextSegment(text=text, page_number=index + 1))
        return segments
    except Exception as exc:
        raise DocumentProcessingError(f"Failed to extract text from the PDF: {exc}") from exc
    finally:
        document.close()


def _extract_docx(file_path: Path) -> list[TextSegment]:
    try:
        from docx import Document
    except ImportError as exc:
        raise DocumentProcessingError(
            "python-docx is not installed. Run: pip install python-docx"
        ) from exc
    try:
        document = Document(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(
            "The DOCX file is corrupted or unreadable."
        ) from exc
    parts: list[str] = []
    try:
        parts.extend(paragraph.text for paragraph in document.paragraphs)
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    parts.append(cell.text)
    except Exception as exc:
        raise DocumentProcessingError(f"Failed to extract text from the DOCX: {exc}") from exc
    text = clean_text("\n".join(parts))
    return [TextSegment(text=text)] if text else []


def _extract_txt(file_path: Path) -> list[TextSegment]:
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise DocumentProcessingError(f"The TXT file could not be read: {exc}") from exc
    cleaned = clean_text(text)
    return [TextSegment(text=cleaned)] if cleaned else []


def extract_document_text(file_path: Path, file_type: str) -> list[TextSegment]:
    """Extract cleaned text segments from a stored document file."""
    if file_type == "pdf":
        return _extract_pdf(file_path)
    if file_type == "docx":
        return _extract_docx(file_path)
    if file_type == "txt":
        return _extract_txt(file_path)
    raise ValidationError(f"Unsupported file type: {file_type}")
