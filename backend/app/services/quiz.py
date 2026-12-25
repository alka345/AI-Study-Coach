"""Auto MCQ quiz generator & scorer powered by Groq (Phase 3, Step 8)."""

from __future__ import annotations

import json
import re
import secrets
from typing import Any, Callable

from app.config import Settings
from app.services.rag import LLMProviderError, call_groq_chat


class QuizGenerationError(RuntimeError):
    """Raised when quiz generation fails validation after retries."""


def generate_share_token() -> str:
    """Create a URL-safe random token for shared quizzes."""
    return secrets.token_urlsafe(12)


def _strip_code_fences(raw: str) -> str:
    text = (raw or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    # Extract outermost JSON object if extra prose surrounded it
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _build_quiz_messages(
    filename: str,
    chunks: list[dict[str, Any]],
    num_questions: int,
    topic: str | None = None,
) -> list[dict[str, str]]:
    context_blocks = [
        f"[Page {c['page_number']}]\n{c['content']}"
        for c in chunks
    ]
    context = "\n\n".join(context_blocks)
    topic_clause = f" Focus especially on the topic: {topic}." if topic else ""

    system_prompt = (
        "You are AI Study Coach generating GATE EE multiple-choice questions strictly from the provided notes. "
        "Return ONLY valid JSON matching this exact schema (no markdown, no extra text):\n"
        "{\n"
        '  "title": "Short quiz title",\n'
        '  "questions": [\n'
        "    {\n"
        '      "question": "Clear MCQ stem",\n'
        '      "options": ["Option A", "Option B", "Option C", "Option D"],\n'
        '      "correct_index": 0,\n'
        '      "explanation": "Short clear explanation grounded in the notes",\n'
        '      "topic": "Short 2-4 word subtopic name",\n'
        '      "source_page": 1\n'
        "    }\n"
        "  ]\n"
        "}\n"
        f"Generate exactly {num_questions} distinct MCQs. Every question must have exactly 4 options, "
        "a valid integer correct_index (0-3), a concise explanation, a short topic label, "
        "and a source_page matching one of the [Page N] headers in the notes."
    )
    user_prompt = f"Document: {filename}.{topic_clause}\n\nNotes:\n{context}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _validate_and_normalize_quiz(
    raw_text: str,
    filename: str,
    valid_pages: set[int],
    expected_count: int,
    fallback_topic: str,
) -> tuple[str, list[dict[str, Any]]]:
    cleaned = _strip_code_fences(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise QuizGenerationError(f"Quiz output was not valid JSON: {exc}") from exc

    raw_questions = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(raw_questions, list) or len(raw_questions) < expected_count:
        raise QuizGenerationError(
            f"Expected {expected_count} MCQs, got {len(raw_questions) if isinstance(raw_questions, list) else 0}."
        )

    default_page = min(valid_pages) if valid_pages else 1
    normalized: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_questions[:expected_count]):
        if not isinstance(item, dict):
            raise QuizGenerationError(f"Question {idx + 1} is not an object.")

        q_text = str(item.get("question", "")).strip()
        options = item.get("options")
        correct_index = item.get("correct_index")
        explanation = str(item.get("explanation", "")).strip()
        topic = str(item.get("topic") or fallback_topic).strip()[:80] or fallback_topic

        if not q_text:
            raise QuizGenerationError(f"Question {idx + 1} is missing question text.")
        if not isinstance(options, list) or len(options) != 4:
            raise QuizGenerationError(f"Question {idx + 1} must have exactly 4 options.")
        clean_options = [str(opt).strip() for opt in options]
        if any(not opt for opt in clean_options):
            raise QuizGenerationError(f"Question {idx + 1} has an empty option.")
        if not isinstance(correct_index, int) or isinstance(correct_index, bool) or not (0 <= correct_index <= 3):
            raise QuizGenerationError(f"Question {idx + 1} has invalid correct_index.")
        if not explanation:
            raise QuizGenerationError(f"Question {idx + 1} is missing an explanation.")

        raw_page = item.get("source_page", default_page)
        try:
            source_page = int(raw_page)
        except (TypeError, ValueError):
            source_page = default_page
        if valid_pages and source_page not in valid_pages:
            source_page = default_page

        normalized.append(
            {
                "question_index": idx,
                "question_text": q_text,
                "options": clean_options,
                "correct_index": correct_index,
                "explanation": explanation,
                "topic": topic,
                "source_page": source_page,
                "source_filename": filename,
            }
        )

    title = str(data.get("title") or f"{fallback_topic} Quiz").strip()[:120]
    return title, normalized


def generate_mcq_quiz(
    filename: str,
    chunks: list[dict[str, Any]],
    settings: Settings,
    num_questions: int = 5,
    topic: str | None = None,
    llm_caller: Callable[[list[dict[str, str]], Settings], str] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Generate a validated MCQ quiz from document chunks via Groq."""
    if not chunks:
        raise QuizGenerationError("This document has no indexed text yet.")

    # Select a representative spread across pages (keep context well inside token limits)
    selected_chunks = chunks
    if len(chunks) > 12:
        step = len(chunks) / 12
        selected_chunks = [chunks[int(i * step)] for i in range(12)]

    valid_pages = {int(c["page_number"]) for c in selected_chunks}
    fallback_topic = (topic or filename.rsplit(".", 1)[0]).strip()[:60] or "Control Systems"
    messages = _build_quiz_messages(filename, selected_chunks, num_questions=num_questions, topic=topic)
    caller = llm_caller or call_groq_chat

    last_error: Exception | None = None
    for _ in range(2):
        try:
            raw = caller(messages, settings)
            return _validate_and_normalize_quiz(
                raw_text=raw,
                filename=filename,
                valid_pages=valid_pages,
                expected_count=num_questions,
                fallback_topic=fallback_topic,
            )
        except LLMProviderError:
            raise
        except QuizGenerationError as exc:
            last_error = exc

    raise QuizGenerationError(f"Could not generate valid MCQs: {last_error}")


def grade_quiz_submission(
    questions: list[dict[str, Any]],
    answers: list[int],
) -> tuple[int, int, dict[str, dict[str, int]], list[dict[str, Any]]]:
    """Grade selected option indices against stored quiz questions."""
    ordered = sorted(questions, key=lambda q: int(q["question_index"]))
    total = len(ordered)
    score = 0
    topic_scores: dict[str, dict[str, int]] = {}
    results: list[dict[str, Any]] = []

    for idx, q in enumerate(ordered):
        selected = answers[idx] if idx < len(answers) else -1
        correct_idx = int(q["correct_index"])
        is_correct = selected == correct_idx
        if is_correct:
            score += 1

        topic = str(q.get("topic") or "General")
        bucket = topic_scores.setdefault(topic, {"correct": 0, "total": 0})
        bucket["total"] += 1
        if is_correct:
            bucket["correct"] += 1

        results.append(
            {
                "question_id": str(q["id"]),
                "question_index": int(q["question_index"]),
                "selected_index": int(selected),
                "correct_index": correct_idx,
                "is_correct": is_correct,
                "explanation": str(q["explanation"]),
                "topic": topic,
                "source_page": int(q["source_page"]),
                "source_filename": str(q.get("source_filename") or ""),
            }
        )

    return score, total, topic_scores, results
