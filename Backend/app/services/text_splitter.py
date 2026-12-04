import re
from dataclasses import dataclass

from app.services.document_parsers import TextSegment


@dataclass
class TextChunk:
    """A chunk of document text ready for embedding."""

    text: str
    page_number: int | None = None
    chunk_index: int = 0


def _hard_split(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split a long paragraph into fixed-size pieces with overlap."""
    pieces: list[str] = []
    step = max(1, chunk_size - overlap)
    start = 0
    while start < len(text):
        piece = text[start : start + chunk_size].strip()
        if piece:
            pieces.append(piece)
        start += step
        if start >= len(text):
            break
    return pieces


def _split_segment(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split one text segment into chunks, preferring paragraph boundaries."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []

    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        candidate = paragraph if not current else f"{current}\n\n{paragraph}"
        if len(candidate) <= chunk_size:
            current = candidate
            continue
        if current:
            pieces.append(current)
        if len(paragraph) > chunk_size:
            pieces.extend(_hard_split(paragraph, chunk_size, overlap))
            current = ""
        else:
            current = paragraph
    if current:
        pieces.append(current)
    return [piece for piece in pieces if piece.strip()]


def split_segments_into_chunks(
    segments: list[TextSegment],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[TextChunk]:
    """Split extracted text segments into indexed chunks for embedding."""
    chunk_size = max(1, chunk_size)
    chunk_overlap = max(0, min(chunk_overlap, chunk_size - 1))
    chunks: list[TextChunk] = []
    for segment in segments:
        for piece in _split_segment(segment.text, chunk_size, chunk_overlap):
            chunks.append(TextChunk(text=piece, page_number=segment.page_number))
    for index, chunk in enumerate(chunks):
        chunk.chunk_index = index
    return chunks
