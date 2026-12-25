"""Phase 3 FastAPI entrypoint for AI Study Coach.

Covers Phase 2 (Google Auth, PDF Upload Queue, pgvector Search, Groq RAG) and
Phase 3 (Auto Quiz + Reports, TextRank Highlights, Revise Today Spaced
Repetition, Weak-Topic Dashboard, Opt-out Email Reminders & Quiz Sharing).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.auth import AuthenticatedUser, get_current_user
from app.config import Settings, get_settings
from app.models import (
    AskRequest,
    AskResponse,
    BetaFeedbackRequest,
    BetaFeedbackResponse,
    ConsentRequest,
    ConsentResponse,
    DashboardSummaryResponse,
    DeleteAccountRequest,
    DeleteAccountResponse,
    DocumentHighlightsResponse,
    DocumentResponse,
    GenerateQuizRequest,
    JobResponse,
    LaunchMetricsResponse,
    LeaderboardEntry,
    LeaderboardResponse,
    QAHistoryItem,
    QuestionReportResponse,
    QuizAttemptResponse,
    QuizDetailResponse,
    QuizQuestionResponse,
    QuizSummaryResponse,
    ReminderPreferencesRequest,
    ReminderPreferencesResponse,
    ReminderPreviewResponse,
    ReportQuestionRequest,
    ReviseTodayResponse,
    RevisionItemResponse,
    RevisionReviewRequest,
    SearchRequest,
    SearchResponse,
    ShareQuizResponse,
    SubmitQuizRequest,
    UploadDocumentResponse,
    UsageSummaryResponse,
    UserProfileResponse,
    WaitlistSignupRequest,
    WaitlistSignupResponse,
)
from app.observability import capture_exception, init_error_tracking
from app.services.analytics import build_dashboard_summary, build_reminder_preview
from app.services.embeddings import Embedder, EmbeddingProviderError, build_embedder
from app.services.ingestion import process_ingestion_job
from app.services.pdf_processor import PDFValidationError, sanitize_filename, validate_pdf_upload
from app.services.queue import RedisJobQueue, build_queue
from app.services.quiz import (
    QuizGenerationError,
    generate_mcq_quiz,
    generate_share_token,
    grade_quiz_submission,
)
from app.services.rag import LLMProviderError, answer_question
from app.services.spaced_repetition import (
    annotate_revision_item,
    compute_next_schedule,
    split_revise_today,
)
from app.services.store import DataStore, DataStoreError, build_store
from app.services.textrank import extract_document_highlights
from app.services.usage import (
    RateLimitExceededError,
    check_ai_quota,
    fake_llm_caller,
    get_usage_summary,
    record_ai_call,
)


def _get_store(request: Request, settings: Settings = Depends(get_settings)) -> DataStore:
    store = getattr(request.app.state, "store", None)
    if store is None:
        try:
            store = build_store(settings)
        except DataStoreError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        request.app.state.store = store
    return store


def _get_embedder(request: Request, settings: Settings = Depends(get_settings)) -> Embedder:
    embedder = getattr(request.app.state, "embedder", None)
    if embedder is None:
        try:
            embedder = build_embedder(settings)
        except EmbeddingProviderError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        request.app.state.embedder = embedder
    return embedder


def _get_queue(request: Request, settings: Settings = Depends(get_settings)) -> RedisJobQueue | None:
    if hasattr(request.app.state, "queue_override"):
        return request.app.state.queue_override
    queue = getattr(request.app.state, "queue", None)
    if queue is None and settings.job_queue_mode == "redis":
        try:
            queue = build_queue(settings)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Redis job queue unavailable: {exc}",
            ) from exc
        request.app.state.queue = queue
    return queue


def _run_inline_job(
    payload: dict[str, str],
    store: DataStore,
    embedder: Embedder,
    settings: Settings,
) -> None:
    try:
        process_ingestion_job(payload, store=store, embedder=embedder, settings=settings)
    except Exception:
        return


def _serialize_quiz_detail(quiz: dict, include_answers: bool = False) -> QuizDetailResponse:
    questions = [
        QuizQuestionResponse(
            id=str(q["id"]),
            question_index=int(q["question_index"]),
            question_text=str(q["question_text"]),
            options=list(q["options"]),
            topic=str(q["topic"]),
            source_page=int(q["source_page"]),
            source_filename=str(q.get("source_filename") or ""),
            correct_index=int(q["correct_index"]) if include_answers else None,
            explanation=str(q["explanation"]) if include_answers else None,
            reported=bool(q.get("reported", False)),
        )
        for q in sorted(quiz.get("questions", []), key=lambda item: int(item["question_index"]))
    ]
    return QuizDetailResponse(
        id=str(quiz["id"]),
        document_id=quiz.get("document_id"),
        title=str(quiz["title"]),
        topic=str(quiz["topic"]),
        share_token=quiz.get("share_token"),
        created_at=str(quiz["created_at"]),
        questions=questions,
    )


def _default_preferences(user: AuthenticatedUser) -> dict:
    return {
        "user_id": user.id,
        "email": user.email,
        "email_reminders_enabled": True,
        "reminder_frequency": "daily",
        "preferred_hour_utc": 13,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def create_app() -> FastAPI:
    settings = get_settings()
    error_tracking_mode = init_error_tracking(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Backend API for AI Study Coach (GATE EE — Control Systems first).",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        capture_exception(exc, {"method": request.method, "path": request.url.path})
        headers: dict[str, str] = {}
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") in settings.frontend_origins:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Credentials"] = "true"
        detail = (
            "An unexpected server error occurred."
            if settings.app_env == "production"
            else f"Server error: {exc}"
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": detail},
            headers=headers,
        )

    @app.get("/", tags=["meta"])
    def read_root() -> dict[str, object]:
        return {
            "message": "Hello from AI Study Coach API!",
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
            "stage": settings.current_stage,
            "stage_name": settings.current_stage_name,
            "docs_url": "/docs",
        }

    @app.get("/health", tags=["meta"])
    def health_check() -> dict[str, object]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
            "stage": settings.current_stage,
            "auth_provider": "google",
            "store": settings.app_store,
            "queue_mode": settings.job_queue_mode,
            "llm_provider": settings.llm_provider,
            "embedding_model": settings.embedding_model,
            "error_tracking": error_tracking_mode,
            "daily_ai_limit_per_user": settings.daily_ai_limit_per_user,
            "fake_ai_mode": settings.fake_ai_mode,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # --- Step 4: Authenticated user identity ---

    @app.get("/api/me", response_model=UserProfileResponse, tags=["auth"])
    def get_me(user: AuthenticatedUser = Depends(get_current_user)) -> UserProfileResponse:
        return UserProfileResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            picture=user.picture,
        )

    # --- Step 5: PDF upload through job queue ---

    @app.post(
        "/api/documents/upload",
        response_model=UploadDocumentResponse,
        status_code=status.HTTP_202_ACCEPTED,
        tags=["documents"],
    )
    async def upload_document(
        request: Request,
        background_tasks: BackgroundTasks,
        file: UploadFile = File(...),
        user: AuthenticatedUser = Depends(get_current_user),
        cfg: Settings = Depends(get_settings),
        store: DataStore = Depends(_get_store),
        queue: RedisJobQueue | None = Depends(_get_queue),
    ) -> UploadDocumentResponse:
        payload = await file.read(cfg.max_upload_bytes + 1)
        safe_name = sanitize_filename(file.filename or "notes.pdf")

        try:
            validate_pdf_upload(
                filename=safe_name,
                content_type=file.content_type,
                payload=payload,
                max_bytes=cfg.max_upload_bytes,
            )
        except PDFValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        document_id = str(uuid4())
        job_id = str(uuid4())
        storage_path = f"{user.id}/{document_id}.pdf"

        store.upload_file(storage_path, payload, content_type="application/pdf")
        doc = store.create_document(
            document_id=document_id,
            user_id=user.id,
            filename=safe_name,
            storage_path=storage_path,
            file_size_bytes=len(payload),
        )
        job = store.create_job(job_id=job_id, document_id=document_id, user_id=user.id)

        job_payload = {
            "job_id": job_id,
            "document_id": document_id,
            "user_id": user.id,
            "storage_path": storage_path,
        }

        if queue is not None:
            try:
                queue.enqueue(job_payload)
            except Exception as exc:
                store.update_document(user.id, document_id, {"status": "failed", "error_message": str(exc)})
                store.update_job(user.id, job_id, {"status": "failed", "error_message": str(exc)})
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Could not queue PDF for processing right now.",
                ) from exc
            queue_mode = "redis"
        else:
            embedder = _get_embedder(request, cfg)
            background_tasks.add_task(_run_inline_job, job_payload, store, embedder, cfg)
            queue_mode = "inline"

        return UploadDocumentResponse(
            document=DocumentResponse(**doc),
            job=JobResponse(**job),
            queue_mode=queue_mode,
        )

    @app.get("/api/documents", response_model=list[DocumentResponse], tags=["documents"])
    def list_documents(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> list[DocumentResponse]:
        return [DocumentResponse(**doc) for doc in store.list_documents(user.id)]

    @app.get("/api/documents/{document_id}", response_model=DocumentResponse, tags=["documents"])
    def get_document(
        document_id: str,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> DocumentResponse:
        doc = store.get_document(user.id, document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        return DocumentResponse(**doc)

    @app.delete("/api/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["documents"])
    def delete_document(
        document_id: str,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> None:
        deleted = store.delete_document(user.id, document_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    @app.get("/api/jobs/{job_id}", response_model=JobResponse, tags=["jobs"])
    def get_job(
        job_id: str,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> JobResponse:
        job = store.get_job(user.id, job_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return JobResponse(**job)

    # --- Step 6: Semantic search over pgvector chunks ---

    @app.post("/api/search", response_model=SearchResponse, tags=["search"])
    def search_notes(
        body: SearchRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        cfg: Settings = Depends(get_settings),
        store: DataStore = Depends(_get_store),
        embedder: Embedder = Depends(_get_embedder),
    ) -> SearchResponse:
        if body.document_id and not store.get_document(user.id, body.document_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

        query_embedding = embedder.embed_query(body.query.strip())
        results = store.search_chunks(
            user_id=user.id,
            query_embedding=query_embedding,
            document_id=body.document_id,
            top_k=body.top_k or cfg.rag_top_k,
            threshold=cfg.rag_similarity_threshold,
        )
        return SearchResponse(query=body.query.strip(), results=results)

    # --- Step 7: RAG Q&A with exact page citations (Groq) ---

    @app.post("/api/qa/ask", response_model=AskResponse, tags=["qa"])
    def ask_notes(
        request: Request,
        body: AskRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        cfg: Settings = Depends(get_settings),
        store: DataStore = Depends(_get_store),
        embedder: Embedder = Depends(_get_embedder),
    ) -> AskResponse:
        if body.document_id and not store.get_document(user.id, body.document_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

        try:
            check_ai_quota(user.id, store, cfg)
        except RateLimitExceededError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=str(exc),
                headers={"Retry-After": str(exc.retry_after_seconds)},
            ) from exc

        llm_caller = getattr(request.app.state, "llm_caller", None)
        if llm_caller is None and cfg.fake_ai_mode:
            llm_caller = fake_llm_caller
        try:
            record = answer_question(
                user_id=user.id,
                question=body.question,
                store=store,
                embedder=embedder,
                settings=cfg,
                document_id=body.document_id,
                top_k=body.top_k,
                llm_caller=llm_caller,
            )
        except LLMProviderError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        record_ai_call(user.id, "ask_notes", store, cfg)
        return AskResponse(
            id=record["id"],
            question=record["question"],
            answer=record["answer"],
            found=record["found"],
            citations=record["citations"],
            model=record.get("model"),
            created_at=record["created_at"],
        )

    @app.get("/api/qa/history", response_model=list[QAHistoryItem], tags=["qa"])
    def qa_history(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> list[QAHistoryItem]:
        return [QAHistoryItem(**item) for item in store.list_qa_messages(user.id)]

    # --- Phase 3, Step 8: Auto Quiz MCQs, Scores & Report Button ---

    @app.post(
        "/api/quizzes/generate",
        response_model=QuizDetailResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["quizzes"],
    )
    def generate_quiz(
        request: Request,
        body: GenerateQuizRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        cfg: Settings = Depends(get_settings),
        store: DataStore = Depends(_get_store),
    ) -> QuizDetailResponse:
        doc = store.get_document(user.id, body.document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        if doc["status"] != "ready":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document is not ready yet. Wait until processing completes.",
            )

        chunks = store.list_document_chunks(user.id, body.document_id)
        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No indexed text found for this document.",
            )

        try:
            check_ai_quota(user.id, store, cfg)
        except RateLimitExceededError as exc:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=str(exc),
                headers={"Retry-After": str(exc.retry_after_seconds)},
            ) from exc

        llm_caller = getattr(request.app.state, "quiz_llm_caller", None) or getattr(
            request.app.state, "llm_caller", None
        )
        if llm_caller is None and cfg.fake_ai_mode:
            llm_caller = fake_llm_caller
        try:
            title, questions = generate_mcq_quiz(
                filename=str(doc["filename"]),
                chunks=chunks,
                settings=cfg,
                num_questions=body.num_questions,
                topic=body.topic,
                llm_caller=llm_caller,
            )
        except LLMProviderError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
        except QuizGenerationError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        record_ai_call(user.id, "generate_quiz", store, cfg)
        quiz_topic = (body.topic or doc["filename"].rsplit(".", 1)[0]).strip()[:80]
        saved = store.create_quiz(
            user_id=user.id,
            document_id=body.document_id,
            title=title,
            topic=quiz_topic,
            questions=questions,
        )
        return _serialize_quiz_detail(saved, include_answers=False)

    @app.get("/api/quizzes", response_model=list[QuizSummaryResponse], tags=["quizzes"])
    def list_quizzes(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> list[QuizSummaryResponse]:
        return [QuizSummaryResponse(**q) for q in store.list_quizzes(user.id)]

    @app.get("/api/quizzes/{quiz_id}", response_model=QuizDetailResponse, tags=["quizzes"])
    def get_quiz(
        quiz_id: str,
        include_answers: bool = False,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> QuizDetailResponse:
        quiz = store.get_quiz_with_questions(user.id, quiz_id)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")
        return _serialize_quiz_detail(quiz, include_answers=include_answers)

    @app.post("/api/quizzes/{quiz_id}/submit", response_model=QuizAttemptResponse, tags=["quizzes"])
    def submit_quiz(
        quiz_id: str,
        body: SubmitQuizRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> QuizAttemptResponse:
        quiz = store.get_quiz_with_questions(user.id, quiz_id)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")

        score, total, topic_scores, results = grade_quiz_submission(quiz["questions"], body.answers)
        attempt = store.create_quiz_attempt(
            {
                "quiz_id": quiz_id,
                "user_id": user.id,
                "taker_name": user.name or user.email,
                "is_shared_submission": False,
                "answers": body.answers,
                "score": score,
                "total_questions": total,
                "topic_scores": topic_scores,
            }
        )

        # Update spaced repetition schedule automatically from quiz performance (Step 10)
        for topic_name, stats in topic_scores.items():
            rating = "missed" if stats["correct"] < stats["total"] else "good"
            existing = store.get_revision_item(user.id, topic_name)
            updated = compute_next_schedule(
                existing=existing,
                topic=topic_name,
                rating=rating,
                document_id=quiz.get("document_id"),
            )
            store.upsert_revision_item(user.id, updated)

        pct = round((score / total) * 100.0, 1) if total > 0 else 0.0
        return QuizAttemptResponse(
            id=str(attempt["id"]),
            quiz_id=quiz_id,
            score=score,
            total_questions=total,
            percentage=pct,
            topic_scores=topic_scores,
            results=results,
            created_at=str(attempt["created_at"]),
        )

    @app.post(
        "/api/quizzes/{quiz_id}/questions/{question_id}/report",
        response_model=QuestionReportResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["quizzes"],
    )
    def report_question(
        quiz_id: str,
        question_id: str,
        body: ReportQuestionRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> QuestionReportResponse:
        quiz = store.get_quiz_with_questions(user.id, quiz_id)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")
        if not any(str(q["id"]) == question_id for q in quiz["questions"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

        report = store.create_question_report(
            user_id=user.id,
            quiz_id=quiz_id,
            question_id=question_id,
            reason=body.reason.strip(),
            details=body.details.strip() if body.details else None,
        )
        return QuestionReportResponse(**report)

    # --- Phase 3, Step 9: Key-Point Highlights (TextRank) ---

    @app.get(
        "/api/documents/{document_id}/highlights",
        response_model=DocumentHighlightsResponse,
        tags=["highlights"],
    )
    def get_document_highlights(
        document_id: str,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> DocumentHighlightsResponse:
        doc = store.get_document(user.id, document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        if doc["status"] != "ready":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document is not ready yet.",
            )

        chunks = store.list_document_chunks(user.id, document_id)
        pages = extract_document_highlights(chunks)
        return DocumentHighlightsResponse(
            document_id=document_id,
            filename=str(doc["filename"]),
            page_count=len(pages),
            method="textrank",
            pages=pages,
        )

    # --- Phase 3, Step 10: Revise Today (Spaced Repetition) ---

    @app.get("/api/revision/today", response_model=ReviseTodayResponse, tags=["revision"])
    def get_revise_today(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> ReviseTodayResponse:
        items = store.list_revision_items(user.id)
        split = split_revise_today(items)
        return ReviseTodayResponse(**split)

    @app.post("/api/revision/review", response_model=RevisionItemResponse, tags=["revision"])
    def review_topic(
        body: RevisionReviewRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> RevisionItemResponse:
        topic_name = body.topic.strip()
        existing = store.get_revision_item(user.id, topic_name)
        updated = compute_next_schedule(
            existing=existing,
            topic=topic_name,
            rating=body.rating,
            document_id=body.document_id,
        )
        saved = store.upsert_revision_item(user.id, updated)
        return RevisionItemResponse(**annotate_revision_item(saved))

    # --- Phase 3, Step 11: Weak-Topic Dashboard, Reminders & Quiz Sharing ---

    @app.get("/api/dashboard/summary", response_model=DashboardSummaryResponse, tags=["dashboard"])
    def dashboard_summary(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> DashboardSummaryResponse:
        summary = build_dashboard_summary(
            documents=store.list_documents(user.id),
            quizzes=store.list_quizzes(user.id),
            attempts=store.list_quiz_attempts(user.id),
            revision_items=store.list_revision_items(user.id),
            reports=store.list_question_reports(user.id),
            total_questions_generated=store.count_user_questions(user.id),
        )
        return DashboardSummaryResponse(**summary)

    @app.get("/api/preferences/reminders", response_model=ReminderPreferencesResponse, tags=["reminders"])
    def get_reminder_preferences(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> ReminderPreferencesResponse:
        pref = store.get_user_preferences(user.id) or _default_preferences(user)
        return ReminderPreferencesResponse(**pref)

    @app.put("/api/preferences/reminders", response_model=ReminderPreferencesResponse, tags=["reminders"])
    def update_reminder_preferences(
        body: ReminderPreferencesRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> ReminderPreferencesResponse:
        freq = "off" if not body.email_reminders_enabled else body.reminder_frequency
        saved = store.upsert_user_preferences(
            user.id,
            {
                "email": user.email,
                "email_reminders_enabled": body.email_reminders_enabled,
                "reminder_frequency": freq,
                "preferred_hour_utc": body.preferred_hour_utc,
            },
        )
        return ReminderPreferencesResponse(**saved)

    @app.get("/api/reminders/preview", response_model=ReminderPreviewResponse, tags=["reminders"])
    def preview_reminder(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> ReminderPreviewResponse:
        pref = store.get_user_preferences(user.id) or _default_preferences(user)
        items = store.list_revision_items(user.id)
        return ReminderPreviewResponse(**build_reminder_preview(pref, items))

    @app.post("/api/quizzes/{quiz_id}/share", response_model=ShareQuizResponse, tags=["quizzes"])
    def share_quiz(
        quiz_id: str,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> ShareQuizResponse:
        quiz = store.get_quiz_with_questions(user.id, quiz_id)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")

        token = quiz.get("share_token") or generate_share_token()
        if not quiz.get("share_token"):
            store.set_quiz_share_token(user.id, quiz_id, token)
        return ShareQuizResponse(
            quiz_id=quiz_id,
            share_token=token,
            share_path=f"/shared-quiz/{token}",
        )

    @app.get("/api/shared-quizzes/{share_token}", response_model=QuizDetailResponse, tags=["shared"])
    def get_shared_quiz(
        share_token: str,
        store: DataStore = Depends(_get_store),
    ) -> QuizDetailResponse:
        quiz = store.get_shared_quiz_by_token(share_token)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shared quiz not found.")
        return _serialize_quiz_detail(quiz, include_answers=False)

    @app.post(
        "/api/shared-quizzes/{share_token}/submit",
        response_model=QuizAttemptResponse,
        tags=["shared"],
    )
    def submit_shared_quiz(
        share_token: str,
        body: SubmitQuizRequest,
        store: DataStore = Depends(_get_store),
    ) -> QuizAttemptResponse:
        quiz = store.get_shared_quiz_by_token(share_token)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shared quiz not found.")

        score, total, topic_scores, results = grade_quiz_submission(quiz["questions"], body.answers)
        attempt = store.create_quiz_attempt(
            {
                "quiz_id": quiz["id"],
                "user_id": None,
                "taker_name": (body.taker_name or "Friend").strip()[:80],
                "is_shared_submission": True,
                "answers": body.answers,
                "score": score,
                "total_questions": total,
                "topic_scores": topic_scores,
            }
        )
        pct = round((score / total) * 100.0, 1) if total > 0 else 0.0
        return QuizAttemptResponse(
            id=str(attempt["id"]),
            quiz_id=str(quiz["id"]),
            score=score,
            total_questions=total,
            percentage=pct,
            topic_scores=topic_scores,
            results=results,
            created_at=str(attempt["created_at"]),
        )

    # --- Phase 4, Step 12: Daily AI Usage Quota ---

    @app.get("/api/usage/me", response_model=UsageSummaryResponse, tags=["usage"])
    def my_usage(
        user: AuthenticatedUser = Depends(get_current_user),
        cfg: Settings = Depends(get_settings),
        store: DataStore = Depends(_get_store),
    ) -> UsageSummaryResponse:
        return UsageSummaryResponse(**get_usage_summary(user.id, store, cfg))

    # --- Phase 4, Step 14: DPDP Act Consent, Export & Account Deletion ---

    @app.get("/api/privacy/consent", response_model=ConsentResponse | None, tags=["privacy"])
    def get_consent(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> ConsentResponse | None:
        row = store.get_user_consent(user.id)
        return ConsentResponse(**row) if row else None

    @app.post("/api/privacy/consent", response_model=ConsentResponse, tags=["privacy"])
    def save_consent(
        body: ConsentRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        cfg: Settings = Depends(get_settings),
        store: DataStore = Depends(_get_store),
    ) -> ConsentResponse:
        if not body.confirmed_age_18_plus:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Account access is limited to users aged 18 and older.",
            )
        if not body.accepted_privacy_policy:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You must accept the privacy policy to continue.",
            )
        row = store.upsert_user_consent(
            user_id=user.id,
            email=user.email,
            policy_version=body.policy_version or cfg.privacy_policy_version,
        )
        return ConsentResponse(**row)

    @app.get("/api/privacy/export", tags=["privacy"])
    def export_my_data(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> dict:
        return store.export_user_data(user.id)

    @app.delete("/api/privacy/account", response_model=DeleteAccountResponse, tags=["privacy"])
    def delete_my_account(
        body: DeleteAccountRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> DeleteAccountResponse:
        if body.confirm_text.strip().upper() != "DELETE":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please type DELETE to confirm permanent account deletion.",
            )
        deleted_docs = store.delete_user_account(user.id)
        return DeleteAccountResponse(
            deleted=True,
            deleted_documents=deleted_docs,
            message="Your account data and uploaded PDFs have been permanently deleted.",
        )

    # --- Phase 4, Step 16: Beta Feedback ---

    @app.post(
        "/api/feedback",
        response_model=BetaFeedbackResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["feedback"],
    )
    def submit_feedback(
        body: BetaFeedbackRequest,
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> BetaFeedbackResponse:
        row = store.create_beta_feedback(
            user_id=user.id,
            email=user.email,
            category=body.category,
            message=body.message.strip(),
            page_path=body.page_path,
        )
        return BetaFeedbackResponse(**row)

    @app.get("/api/feedback", response_model=list[BetaFeedbackResponse], tags=["feedback"])
    def list_my_feedback(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> list[BetaFeedbackResponse]:
        return [BetaFeedbackResponse(**row) for row in store.list_beta_feedback(user.id)]

    # --- Phase 5: Read-only ML & DL evaluation results table ---

    @app.get("/api/ml/results", tags=["ml"])
    def get_ml_results() -> dict:
        results_dir = Path(__file__).resolve().parent.parent.parent / "ml" / "results"
        kp_path = results_dir / "keypoint_comparison.json"
        fg_path = results_dir / "forgetting_comparison.json"
        return {
            "keypoints": json.loads(kp_path.read_text(encoding="utf-8")) if kp_path.exists() else None,
            "forgetting": json.loads(fg_path.read_text(encoding="utf-8")) if fg_path.exists() else None,
        }

    # --- Phase 6: Launch Month (Leaderboard, Waitlist & Goal Metrics) ---

    @app.get(
        "/api/shared-quizzes/{share_token}/leaderboard",
        response_model=LeaderboardResponse,
        tags=["shared"],
    )
    def get_shared_quiz_leaderboard(
        share_token: str,
        store: DataStore = Depends(_get_store),
    ) -> LeaderboardResponse:
        quiz = store.get_shared_quiz_by_token(share_token)
        if not quiz:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shared quiz not found.")
        rows = store.list_shared_quiz_attempts(str(quiz["id"]), limit=25)
        entries = [
            LeaderboardEntry(
                rank=idx,
                taker_name=str(row.get("taker_name") or "Friend"),
                score=int(row["score"]),
                total_questions=int(row["total_questions"]),
                percentage=round(
                    (int(row["score"]) / max(1, int(row["total_questions"]))) * 100.0,
                    1,
                ),
                created_at=str(row["created_at"]),
            )
            for idx, row in enumerate(rows, start=1)
        ]
        return LeaderboardResponse(
            quiz_id=str(quiz["id"]),
            title=str(quiz["title"]),
            topic=str(quiz["topic"]),
            total_submissions=len(entries),
            entries=entries,
        )

    @app.post(
        "/api/waitlist",
        response_model=WaitlistSignupResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["launch"],
    )
    def join_waitlist(
        body: WaitlistSignupRequest,
        store: DataStore = Depends(_get_store),
    ) -> WaitlistSignupResponse:
        if not body.confirmed_age_18_plus:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="AI Study Coach is limited to students aged 18 and older.",
            )
        if "@" not in body.email or "." not in body.email.split("@")[-1]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter a valid email address.",
            )
        _, already = store.create_waitlist_signup(
            email=body.email,
            name=body.name,
            college=body.college,
            referral_code=body.referral_code,
        )
        return WaitlistSignupResponse(
            joined=True,
            already_registered=already,
            message=(
                "You're already on the waitlist!"
                if already
                else "Welcome! You've joined the GATE EE early-access waitlist."
            ),
        )

    @app.get("/api/launch/metrics", response_model=LaunchMetricsResponse, tags=["launch"])
    def launch_metrics(
        user: AuthenticatedUser = Depends(get_current_user),
        store: DataStore = Depends(_get_store),
    ) -> LaunchMetricsResponse:
        _ = user
        return LaunchMetricsResponse(**store.get_launch_metrics())

    return app


app = create_app()
