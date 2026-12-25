"""PDF validation, page-by-page extraction, and citation-preserving chunking."""

from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass


ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}


class PDFValidationError(ValueError):
    """Raised when an uploaded file fails PDF safety or content checks."""


@dataclass(frozen=True)
class PageText:
    page_number: int
    text: str


@dataclass(frozen=True)
class TextChunk:
    page_number: int
    chunk_index: int
    content: str


def sanitize_filename(filename: str) -> str:
    """Strip directory components and keep a safe display filename."""
    base = os.path.basename((filename or "notes.pdf").replace("\\", "/")).strip()
    cleaned = re.sub(r"[^A-Za-z0-9._\- ()]+", "_", base)
    return cleaned[:160] or "notes.pdf"


def validate_pdf_upload(
    filename: str,
    content_type: str | None,
    payload: bytes,
    max_bytes: int,
) -> None:
    """Validate extension, MIME type, size limit, and PDF magic header."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise PDFValidationError("Only PDF files (.pdf) are supported.")

    normalized_type = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized_type and normalized_type not in ALLOWED_CONTENT_TYPES:
        raise PDFValidationError("Invalid file type. Please upload a PDF document.")

    if not payload:
        raise PDFValidationError("The uploaded file is empty.")

    if len(payload) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise PDFValidationError(f"File exceeds the {limit_mb} MB upload limit.")

    if not payload.startswith(b"%PDF-"):
        raise PDFValidationError("The uploaded file is not a valid PDF document.")


def _normalize_whitespace(text: str) -> str:
    text = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf_pages(payload: bytes) -> tuple[int, list[PageText]]:
    """Extract readable text from each PDF page, preserving 1-based page numbers."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(payload))
    except Exception as exc:
        raise PDFValidationError("Could not read this PDF file. It may be corrupted.") from exc

    if reader.is_encrypted:
        raise PDFValidationError("Password-protected PDFs are not supported in version 1.")

    total_pages = len(reader.pages)
    if total_pages == 0:
        raise PDFValidationError("This PDF has no pages.")

    pages: list[PageText] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception:
            raw_text = ""
        cleaned = _normalize_whitespace(raw_text)
        if cleaned:
            pages.append(PageText(page_number=idx, text=cleaned))

    if not pages:
        raise PDFValidationError(
            "No selectable text was found. Scanned or handwritten PDFs are not supported yet."
        )

    return total_pages, pages


def _split_page_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split a single page's text on sentence/word boundaries with overlap."""
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start = 0
    length = len(text)
    safe_overlap = min(max(overlap, 0), max(chunk_size // 3, 0))

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            # Prefer ending at a paragraph, sentence boundary, or whitespace
            window = text[start:end]
            split_at = max(
                window.rfind("\n\n"),
                window.rfind(". "),
                window.rfind("? "),
                window.rfind("! "),
                window.rfind("; "),
            )
            if split_at >= int(chunk_size * 0.5):
                end = start + split_at + 1
            else:
                space_at = window.rfind(" ")
                if space_at >= int(chunk_size * 0.5):
                    end = start + space_at

        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= length:
            break

        next_start = max(end - safe_overlap, start + 1)
        start = next_start

    return chunks


def chunk_pages(
    pages: list[PageText],
    chunk_size: int = 900,
    overlap: int = 150,
) -> list[TextChunk]:
    """Convert extracted pages into overlapping chunks with exact page numbers."""
    chunks: list[TextChunk] = []
    chunk_index = 0
    for page in pages:
        pieces = _split_page_text(page.text, chunk_size=chunk_size, overlap=overlap)
        for piece in pieces:
            chunks.append(
                TextChunk(
                    page_number=page.page_number,
                    chunk_index=chunk_index,
                    content=piece,
                )
            )
            chunk_index += 1
    return chunks
