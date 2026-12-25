"""PDF ingestion pipeline executed by the Redis worker (or inline dev mode)."""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.services.embeddings import Embedder
from app.services.pdf_processor import PDFValidationError, chunk_pages, extract_pdf_pages
from app.services.store import DataStore

logger = logging.getLogger(__name__)


def process_ingestion_job(
    job_payload: dict[str, Any],
    store: DataStore,
    embedder: Embedder,
    settings: Settings,
) -> dict[str, Any]:
    """Download a user's PDF, extract/chunk pages, embed text, and save to pgvector."""
    job_id = str(job_payload["job_id"])
    document_id = str(job_payload["document_id"])
    user_id = str(job_payload["user_id"])
    storage_path = str(job_payload["storage_path"])

    existing_job = store.get_job(user_id, job_id)
    attempts = int(existing_job.get("attempts", 0)) + 1 if existing_job else 1

    store.update_job(
        user_id,
        job_id,
        {"status": "processing", "attempts": attempts, "error_message": None},
    )
    store.update_document(
        user_id,
        document_id,
        {"status": "processing", "error_message": None},
    )

    try:
        pdf_bytes = store.download_file(storage_path)
        total_pages, pages = extract_pdf_pages(pdf_bytes)
        chunks = chunk_pages(
            pages,
            chunk_size=settings.chunk_size_chars,
            overlap=settings.chunk_overlap_chars,
        )
        if not chunks:
            raise PDFValidationError("No readable text chunks could be created from this PDF.")

        embeddings = embedder.embed_texts([chunk.content for chunk in chunks])
        chunk_records = [
            {
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "embedding": embedding,
            }
            for chunk, embedding in zip(chunks, embeddings)
        ]

        stored_count = store.replace_document_chunks(user_id, document_id, chunk_records)

        updated_doc = store.update_document(
            user_id,
            document_id,
            {
                "status": "ready",
                "page_count": total_pages,
                "chunk_count": stored_count,
                "error_message": None,
            },
        )
        store.update_job(
            user_id,
            job_id,
            {"status": "ready", "error_message": None},
        )
        return updated_doc or {"id": document_id, "status": "ready"}
    except Exception as exc:
        message = str(exc)
        logger.warning("Ingestion job %s failed (attempt %s): %s", job_id, attempts, message)
        store.update_document(
            user_id,
            document_id,
            {"status": "failed", "error_message": message},
        )
        store.update_job(
            user_id,
            job_id,
            {"status": "failed", "error_message": message},
        )
        raise
