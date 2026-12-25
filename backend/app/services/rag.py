"""RAG question answering service powered by Groq with strict page citations."""

from __future__ import annotations

import time
from typing import Any, Callable

import httpx

from app.config import Settings
from app.services.embeddings import Embedder
from app.services.store import DataStore

NOT_FOUND_MESSAGE = "I could not find the answer in your notes."


class LLMProviderError(RuntimeError):
    """Raised when the Groq API call fails after retries."""


def _build_excerpt(text: str, limit: int = 240) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def _looks_like_not_found(answer: str) -> bool:
    normalized = answer.strip().lower()
    markers = (
        "could not find the answer in your notes",
        "not found in your notes",
        "not found in the provided notes",
        "answer isn't in the notes",
        "answer is not in the notes",
        "does not contain enough information",
        "not mentioned in the provided",
    )
    return any(marker in normalized for marker in markers)


def call_groq_chat(
    messages: list[dict[str, str]],
    settings: Settings,
    http_post: Callable[..., httpx.Response] | None = None,
) -> str:
    """Call Groq's OpenAI-compatible chat completions endpoint with retries."""
    if not settings.groq_api_key:
        raise LLMProviderError(
            "GROQ_API_KEY is not configured. Add it to backend/.env or your host settings."
        )

    url = f"{settings.groq_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": settings.groq_model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 2048,
    }

    last_error: Exception | None = None
    attempts = max(settings.groq_max_retries, 0) + 1

    for attempt in range(1, attempts + 1):
        try:
            if http_post is not None:
                response = http_post(url, headers=headers, json=body, timeout=settings.groq_timeout_seconds)
            else:
                response = httpx.post(url, headers=headers, json=body, timeout=settings.groq_timeout_seconds)

            if response.status_code in {429, 500, 502, 503, 504} and attempt < attempts:
                time.sleep(0.5 * attempt)
                continue

            if response.status_code >= 400:
                detail = ""
                try:
                    detail = response.json().get("error", {}).get("message", "")
                except Exception:
                    detail = ""
                suffix = f" ({detail})" if detail else ""
                raise LLMProviderError(f"Groq API returned HTTP {response.status_code}{suffix}.")

            data = response.json()
            content = data["choices"][0]["message"]["content"]
            return str(content).strip()
        except Exception as exc:
            last_error = exc
            if attempt < attempts:
                time.sleep(0.5 * attempt)
                continue

    raise LLMProviderError(f"Could not get an answer from Groq right now: {last_error}") from last_error


def _build_rag_messages(question: str, chunks: list[dict[str, Any]]) -> list[dict[str, str]]:
    context_blocks = []
    for idx, chunk in enumerate(chunks, start=1):
        context_blocks.append(
            f"[Excerpt {idx} | File: {chunk['filename']} | Page {chunk['page_number']}]\n"
            f"{chunk['content']}"
        )
    context = "\n\n".join(context_blocks)

    system_prompt = (
        "You are AI Study Coach for GATE EE students. "
        "Answer the student's question using ONLY the provided note excerpts. "
        "Always cite the exact source page numbers inline using [Page N]. "
        f"If the excerpts do not clearly contain the answer, respond with exactly: \"{NOT_FOUND_MESSAGE}\" "
        "Do not invent formulas, facts, or page numbers."
    )
    user_prompt = f"Notes excerpts:\n{context}\n\nQuestion: {question}"

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def answer_question(
    user_id: str,
    question: str,
    store: DataStore,
    embedder: Embedder,
    settings: Settings,
    document_id: str | None = None,
    top_k: int | None = None,
    llm_caller: Callable[[list[dict[str, str]], Settings], str] | None = None,
) -> dict[str, Any]:
    """Retrieve user-scoped chunks and generate a strictly page-cited answer."""
    clean_question = question.strip()
    query_embedding = embedder.embed_query(clean_question)
    matches = store.search_chunks(
        user_id=user_id,
        query_embedding=query_embedding,
        document_id=document_id,
        top_k=top_k or settings.rag_top_k,
        threshold=settings.rag_similarity_threshold,
    )

    if not matches:
        record = {
            "document_id": document_id,
            "question": clean_question,
            "answer": NOT_FOUND_MESSAGE,
            "found": False,
            "citations": [],
            "model": settings.groq_model,
        }
        return store.create_qa_message(user_id, record)

    messages = _build_rag_messages(clean_question, matches)
    caller = llm_caller or call_groq_chat
    raw_answer = caller(messages, settings)

    if not raw_answer or _looks_like_not_found(raw_answer):
        record = {
            "document_id": document_id,
            "question": clean_question,
            "answer": NOT_FOUND_MESSAGE,
            "found": False,
            "citations": [],
            "model": settings.groq_model,
        }
        return store.create_qa_message(user_id, record)

    citations = [
        {
            "document_id": match["document_id"],
            "filename": match["filename"],
            "page_number": match["page_number"],
            "excerpt": _build_excerpt(match["content"]),
            "similarity": round(float(match["similarity"]), 4),
        }
        for match in matches
    ]

    record = {
        "document_id": document_id,
        "question": clean_question,
        "answer": raw_answer,
        "found": True,
        "citations": citations,
        "model": settings.groq_model,
    }
    return store.create_qa_message(user_id, record)
