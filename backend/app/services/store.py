"""Data store abstraction for Supabase (Postgres + pgvector + Storage) and tests.

Every read, search, update, and delete strictly scopes by `user_id` so one
account can never access another account's files, chunks, jobs, or Q&A history.
"""

from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any, Protocol
from uuid import uuid4

from app.config import Settings
from app.services.embeddings import cosine_similarity


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DataStoreError(RuntimeError):
    """Raised when database or storage operations fail."""


class DataStore(Protocol):
    def upload_file(self, storage_path: str, payload: bytes, content_type: str = "application/pdf") -> None:
        ...

    def download_file(self, storage_path: str) -> bytes:
        ...

    def delete_file(self, storage_path: str) -> None:
        ...

    def create_document(
        self,
        document_id: str,
        user_id: str,
        filename: str,
        storage_path: str,
        file_size_bytes: int,
    ) -> dict[str, Any]:
        ...

    def list_documents(self, user_id: str) -> list[dict[str, Any]]:
        ...

    def get_document(self, user_id: str, document_id: str) -> dict[str, Any] | None:
        ...

    def update_document(
        self,
        user_id: str,
        document_id: str,
        fields: dict[str, Any],
    ) -> dict[str, Any] | None:
        ...

    def delete_document(self, user_id: str, document_id: str) -> bool:
        ...

    def create_job(self, job_id: str, document_id: str, user_id: str) -> dict[str, Any]:
        ...

    def get_job(self, user_id: str, job_id: str) -> dict[str, Any] | None:
        ...

    def update_job(self, user_id: str, job_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        ...

    def replace_document_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: list[dict[str, Any]],
    ) -> int:
        ...

    def search_chunks(
        self,
        user_id: str,
        query_embedding: list[float],
        document_id: str | None = None,
        top_k: int = 5,
        threshold: float = 0.2,
    ) -> list[dict[str, Any]]:
        ...

    def create_qa_message(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        ...

    def list_qa_messages(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        ...

    def list_document_chunks(self, user_id: str, document_id: str) -> list[dict[str, Any]]:
        ...

    # --- Phase 3: Quizzes, attempts, reports ---
    def create_quiz(
        self,
        user_id: str,
        document_id: str | None,
        title: str,
        topic: str,
        questions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        ...

    def list_quizzes(self, user_id: str) -> list[dict[str, Any]]:
        ...

    def get_quiz_with_questions(self, user_id: str, quiz_id: str) -> dict[str, Any] | None:
        ...

    def set_quiz_share_token(self, user_id: str, quiz_id: str, share_token: str) -> dict[str, Any] | None:
        ...

    def get_shared_quiz_by_token(self, share_token: str) -> dict[str, Any] | None:
        ...

    def create_quiz_attempt(self, record: dict[str, Any]) -> dict[str, Any]:
        ...

    def list_quiz_attempts(self, user_id: str, quiz_id: str | None = None) -> list[dict[str, Any]]:
        ...

    def create_question_report(
        self,
        user_id: str,
        quiz_id: str,
        question_id: str,
        reason: str,
        details: str | None = None,
    ) -> dict[str, Any]:
        ...

    def list_question_reports(self, user_id: str) -> list[dict[str, Any]]:
        ...

    def count_user_questions(self, user_id: str) -> int:
        ...

    # --- Phase 3: Revision items (spaced repetition) ---
    def get_revision_item(self, user_id: str, topic: str) -> dict[str, Any] | None:
        ...

    def upsert_revision_item(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        ...

    def list_revision_items(self, user_id: str) -> list[dict[str, Any]]:
        ...

    # --- Phase 3: Reminder preferences ---
    def get_user_preferences(self, user_id: str) -> dict[str, Any] | None:
        ...

    def upsert_user_preferences(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        ...

    # --- Phase 4: AI usage tracking, DPDP consent, export/deletion & feedback ---
    def record_ai_usage(
        self,
        user_id: str,
        feature: str,
        provider: str,
        estimated_cost_usd: float,
    ) -> dict[str, Any]:
        ...

    def get_user_daily_ai_usage(self, user_id: str, day_start_iso: str) -> int:
        ...

    def get_monthly_ai_usage(self, month_start_iso: str) -> tuple[int, float]:
        ...

    def get_user_consent(self, user_id: str) -> dict[str, Any] | None:
        ...

    def upsert_user_consent(
        self,
        user_id: str,
        email: str | None,
        policy_version: str,
    ) -> dict[str, Any]:
        ...

    def create_beta_feedback(
        self,
        user_id: str,
        email: str | None,
        category: str,
        message: str,
        page_path: str | None = None,
    ) -> dict[str, Any]:
        ...

    def list_beta_feedback(self, user_id: str) -> list[dict[str, Any]]:
        ...

    def export_user_data(self, user_id: str) -> dict[str, Any]:
        ...

    def delete_user_account(self, user_id: str) -> int:
        ...

    # --- Phase 6: Shared quiz leaderboard, waitlist & launch metrics ---
    def list_shared_quiz_attempts(self, quiz_id: str, limit: int = 25) -> list[dict[str, Any]]:
        ...

    def create_waitlist_signup(
        self,
        email: str,
        name: str | None = None,
        college: str | None = None,
        referral_code: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        ...

    def get_launch_metrics(self) -> dict[str, Any]:
        ...


class SupabaseDataStore:
    """Production store backed by Supabase Postgres, pgvector, and private Storage."""

    def __init__(self, settings: Settings) -> None:
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise DataStoreError(
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required when APP_STORE=supabase."
            )
        from supabase import create_client

        self.bucket = settings.supabase_storage_bucket
        self.client = create_client(settings.supabase_url, settings.supabase_service_role_key)

    def upload_file(self, storage_path: str, payload: bytes, content_type: str = "application/pdf") -> None:
        self.client.storage.from_(self.bucket).upload(
            path=storage_path,
            file=payload,
            file_options={"content-type": content_type, "upsert": "true"},
        )

    def download_file(self, storage_path: str) -> bytes:
        return self.client.storage.from_(self.bucket).download(storage_path)

    def delete_file(self, storage_path: str) -> None:
        self.client.storage.from_(self.bucket).remove([storage_path])

    def create_document(
        self,
        document_id: str,
        user_id: str,
        filename: str,
        storage_path: str,
        file_size_bytes: int,
    ) -> dict[str, Any]:
        row = {
            "id": document_id,
            "user_id": user_id,
            "filename": filename,
            "storage_path": storage_path,
            "file_size_bytes": file_size_bytes,
            "page_count": 0,
            "chunk_count": 0,
            "status": "queued",
            "error_message": None,
        }
        res = self.client.table("documents").insert(row).execute()
        return res.data[0]

    def list_documents(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("documents")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        return res.data or []

    def get_document(self, user_id: str, document_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("documents")
            .select("*")
            .eq("id", document_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def update_document(
        self,
        user_id: str,
        document_id: str,
        fields: dict[str, Any],
    ) -> dict[str, Any] | None:
        res = (
            self.client.table("documents")
            .update(fields)
            .eq("id", document_id)
            .eq("user_id", user_id)
            .execute()
        )
        return res.data[0] if res.data else None

    def delete_document(self, user_id: str, document_id: str) -> bool:
        doc = self.get_document(user_id, document_id)
        if not doc:
            return False
        self.client.table("documents").delete().eq("id", document_id).eq("user_id", user_id).execute()
        try:
            self.delete_file(doc["storage_path"])
        except Exception:
            pass
        return True

    def create_job(self, job_id: str, document_id: str, user_id: str) -> dict[str, Any]:
        row = {
            "id": job_id,
            "document_id": document_id,
            "user_id": user_id,
            "status": "queued",
            "attempts": 0,
            "error_message": None,
        }
        res = self.client.table("ingestion_jobs").insert(row).execute()
        return res.data[0]

    def get_job(self, user_id: str, job_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("ingestion_jobs")
            .select("*")
            .eq("id", job_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def update_job(self, user_id: str, job_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        res = (
            self.client.table("ingestion_jobs")
            .update(fields)
            .eq("id", job_id)
            .eq("user_id", user_id)
            .execute()
        )
        return res.data[0] if res.data else None

    def replace_document_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: list[dict[str, Any]],
    ) -> int:
        (
            self.client.table("document_chunks")
            .delete()
            .eq("document_id", document_id)
            .eq("user_id", user_id)
            .execute()
        )
        if not chunks:
            return 0
        rows = [
            {
                "document_id": document_id,
                "user_id": user_id,
                "page_number": chunk["page_number"],
                "chunk_index": chunk["chunk_index"],
                "content": chunk["content"],
                "embedding": chunk["embedding"],
            }
            for chunk in chunks
        ]
        # Insert in batches to keep request payloads modest
        batch_size = 50
        for i in range(0, len(rows), batch_size):
            self.client.table("document_chunks").insert(rows[i : i + batch_size]).execute()
        return len(rows)

    def search_chunks(
        self,
        user_id: str,
        query_embedding: list[float],
        document_id: str | None = None,
        top_k: int = 5,
        threshold: float = 0.2,
    ) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "query_embedding": query_embedding,
            "p_user_id": user_id,
            "p_document_id": document_id,
            "match_count": top_k,
            "match_threshold": threshold,
        }
        res = self.client.rpc("match_document_chunks", payload).execute()
        rows = res.data or []
        return [
            {
                "chunk_id": str(row["id"]),
                "document_id": str(row["document_id"]),
                "filename": row["filename"],
                "page_number": int(row["page_number"]),
                "chunk_index": int(row["chunk_index"]),
                "content": row["content"],
                "similarity": float(row["similarity"]),
            }
            for row in rows
        ]

    def create_qa_message(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        row = {
            "id": record.get("id", str(uuid4())),
            "user_id": user_id,
            "document_id": record.get("document_id"),
            "question": record["question"],
            "answer": record["answer"],
            "found": bool(record["found"]),
            "citations": record.get("citations", []),
            "model": record.get("model"),
        }
        res = self.client.table("qa_messages").insert(row).execute()
        return res.data[0]

    def list_qa_messages(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        res = (
            self.client.table("qa_messages")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return res.data or []

    def list_document_chunks(self, user_id: str, document_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("document_chunks")
            .select("id, document_id, page_number, chunk_index, content")
            .eq("user_id", user_id)
            .eq("document_id", document_id)
            .order("page_number")
            .order("chunk_index")
            .execute()
        )
        return res.data or []

    def create_quiz(
        self,
        user_id: str,
        document_id: str | None,
        title: str,
        topic: str,
        questions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        quiz_id = str(uuid4())
        quiz_row = {
            "id": quiz_id,
            "user_id": user_id,
            "document_id": document_id,
            "title": title,
            "topic": topic,
        }
        quiz_res = self.client.table("quizzes").insert(quiz_row).execute()
        quiz = quiz_res.data[0]
        q_rows = [
            {
                "id": str(uuid4()),
                "quiz_id": quiz_id,
                "user_id": user_id,
                "question_index": q["question_index"],
                "question_text": q["question_text"],
                "options": q["options"],
                "correct_index": q["correct_index"],
                "explanation": q["explanation"],
                "topic": q["topic"],
                "source_page": q["source_page"],
                "source_filename": q.get("source_filename", ""),
            }
            for q in questions
        ]
        q_res = self.client.table("quiz_questions").insert(q_rows).execute()
        saved_questions = sorted(q_res.data or [], key=lambda item: item["question_index"])
        return {**quiz, "questions": saved_questions}

    def list_quizzes(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("quizzes")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        quizzes = res.data or []
        if not quizzes:
            return []
        q_res = self.client.table("quiz_questions").select("quiz_id").eq("user_id", user_id).execute()
        counts: dict[str, int] = {}
        for row in q_res.data or []:
            qid = str(row["quiz_id"])
            counts[qid] = counts.get(qid, 0) + 1
        attempts = self.list_quiz_attempts(user_id)
        latest_by_quiz: dict[str, dict[str, Any]] = {}
        for attempt in attempts:
            qid = str(attempt["quiz_id"])
            if qid not in latest_by_quiz:
                latest_by_quiz[qid] = attempt
        output = []
        for quiz in quizzes:
            qid = str(quiz["id"])
            latest = latest_by_quiz.get(qid)
            output.append(
                {
                    **quiz,
                    "question_count": counts.get(qid, 0),
                    "latest_score": latest["score"] if latest else None,
                    "latest_total": latest["total_questions"] if latest else None,
                }
            )
        return output

    def get_quiz_with_questions(self, user_id: str, quiz_id: str) -> dict[str, Any] | None:
        quiz_res = (
            self.client.table("quizzes")
            .select("*")
            .eq("id", quiz_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not quiz_res.data:
            return None
        quiz = quiz_res.data[0]
        q_res = (
            self.client.table("quiz_questions")
            .select("*")
            .eq("quiz_id", quiz_id)
            .eq("user_id", user_id)
            .order("question_index")
            .execute()
        )
        r_res = (
            self.client.table("question_reports")
            .select("question_id")
            .eq("quiz_id", quiz_id)
            .eq("user_id", user_id)
            .execute()
        )
        reported_ids = {str(r["question_id"]) for r in (r_res.data or [])}
        questions = [
            {**q, "reported": str(q["id"]) in reported_ids}
            for q in (q_res.data or [])
        ]
        return {**quiz, "questions": questions}

    def set_quiz_share_token(self, user_id: str, quiz_id: str, share_token: str) -> dict[str, Any] | None:
        res = (
            self.client.table("quizzes")
            .update({"share_token": share_token})
            .eq("id", quiz_id)
            .eq("user_id", user_id)
            .execute()
        )
        return res.data[0] if res.data else None

    def get_shared_quiz_by_token(self, share_token: str) -> dict[str, Any] | None:
        quiz_res = (
            self.client.table("quizzes")
            .select("*")
            .eq("share_token", share_token)
            .limit(1)
            .execute()
        )
        if not quiz_res.data:
            return None
        quiz = quiz_res.data[0]
        q_res = (
            self.client.table("quiz_questions")
            .select("*")
            .eq("quiz_id", quiz["id"])
            .order("question_index")
            .execute()
        )
        return {**quiz, "questions": q_res.data or []}

    def create_quiz_attempt(self, record: dict[str, Any]) -> dict[str, Any]:
        row = {
            "id": record.get("id", str(uuid4())),
            "quiz_id": record["quiz_id"],
            "user_id": record.get("user_id"),
            "taker_name": record.get("taker_name"),
            "is_shared_submission": bool(record.get("is_shared_submission", False)),
            "answers": record["answers"],
            "score": int(record["score"]),
            "total_questions": int(record["total_questions"]),
            "topic_scores": record.get("topic_scores", {}),
        }
        res = self.client.table("quiz_attempts").insert(row).execute()
        return res.data[0]

    def list_quiz_attempts(self, user_id: str, quiz_id: str | None = None) -> list[dict[str, Any]]:
        query = (
            self.client.table("quiz_attempts")
            .select("*")
            .eq("user_id", user_id)
            .eq("is_shared_submission", False)
        )
        if quiz_id:
            query = query.eq("quiz_id", quiz_id)
        res = query.order("created_at", desc=True).execute()
        return res.data or []

    def create_question_report(
        self,
        user_id: str,
        quiz_id: str,
        question_id: str,
        reason: str,
        details: str | None = None,
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "question_id": question_id,
            "quiz_id": quiz_id,
            "user_id": user_id,
            "reason": reason,
            "details": details,
            "status": "open",
        }
        res = self.client.table("question_reports").insert(row).execute()
        return res.data[0]

    def list_question_reports(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("question_reports")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        return res.data or []

    def count_user_questions(self, user_id: str) -> int:
        res = self.client.table("quiz_questions").select("id").eq("user_id", user_id).execute()
        return len(res.data or [])

    def get_revision_item(self, user_id: str, topic: str) -> dict[str, Any] | None:
        res = (
            self.client.table("revision_items")
            .select("*")
            .eq("user_id", user_id)
            .eq("topic", topic)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def upsert_revision_item(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        row = {
            "user_id": user_id,
            "document_id": record.get("document_id"),
            "topic": record["topic"],
            "repetitions": int(record["repetitions"]),
            "interval_days": float(record["interval_days"]),
            "ease_factor": float(record["ease_factor"]),
            "last_result": record["last_result"],
            "times_correct": int(record["times_correct"]),
            "times_wrong": int(record["times_wrong"]),
            "last_reviewed_at": record["last_reviewed_at"],
            "next_review_at": record["next_review_at"],
        }
        res = self.client.table("revision_items").upsert(row, on_conflict="user_id,topic").execute()
        return res.data[0]

    def list_revision_items(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("revision_items")
            .select("*")
            .eq("user_id", user_id)
            .order("next_review_at")
            .execute()
        )
        return res.data or []

    def get_user_preferences(self, user_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("user_preferences")
            .select("*")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def upsert_user_preferences(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        row = {
            "user_id": user_id,
            "email": record.get("email"),
            "email_reminders_enabled": bool(record["email_reminders_enabled"]),
            "reminder_frequency": record["reminder_frequency"],
            "preferred_hour_utc": int(record["preferred_hour_utc"]),
        }
        res = self.client.table("user_preferences").upsert(row, on_conflict="user_id").execute()
        return res.data[0]

    def record_ai_usage(
        self,
        user_id: str,
        feature: str,
        provider: str,
        estimated_cost_usd: float,
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "user_id": user_id,
            "feature": feature,
            "provider": provider,
            "estimated_cost_usd": float(estimated_cost_usd),
        }
        res = self.client.table("ai_usage_logs").insert(row).execute()
        return res.data[0]

    def get_user_daily_ai_usage(self, user_id: str, day_start_iso: str) -> int:
        res = (
            self.client.table("ai_usage_logs")
            .select("id")
            .eq("user_id", user_id)
            .gte("created_at", day_start_iso)
            .execute()
        )
        return len(res.data or [])

    def get_monthly_ai_usage(self, month_start_iso: str) -> tuple[int, float]:
        res = (
            self.client.table("ai_usage_logs")
            .select("estimated_cost_usd")
            .gte("created_at", month_start_iso)
            .execute()
        )
        rows = res.data or []
        total_cost = sum(float(r.get("estimated_cost_usd", 0.0)) for r in rows)
        return len(rows), total_cost

    def get_user_consent(self, user_id: str) -> dict[str, Any] | None:
        res = (
            self.client.table("user_consents")
            .select("*")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def upsert_user_consent(
        self,
        user_id: str,
        email: str | None,
        policy_version: str,
    ) -> dict[str, Any]:
        row = {
            "user_id": user_id,
            "email": email,
            "confirmed_age_18_plus": True,
            "accepted_privacy_policy": True,
            "policy_version": policy_version,
            "accepted_at": _now_iso(),
        }
        res = self.client.table("user_consents").upsert(row, on_conflict="user_id").execute()
        return res.data[0]

    def create_beta_feedback(
        self,
        user_id: str,
        email: str | None,
        category: str,
        message: str,
        page_path: str | None = None,
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "user_id": user_id,
            "email": email,
            "category": category,
            "message": message,
            "page_path": page_path,
            "status": "open",
        }
        res = self.client.table("beta_feedback").insert(row).execute()
        return res.data[0]

    def list_beta_feedback(self, user_id: str) -> list[dict[str, Any]]:
        res = (
            self.client.table("beta_feedback")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        return res.data or []

    def export_user_data(self, user_id: str) -> dict[str, Any]:
        return {
            "exported_at": _now_iso(),
            "user_id": user_id,
            "documents": self.list_documents(user_id),
            "qa_messages": self.list_qa_messages(user_id, limit=500),
            "quizzes": self.list_quizzes(user_id),
            "quiz_attempts": self.list_quiz_attempts(user_id),
            "question_reports": self.list_question_reports(user_id),
            "revision_items": self.list_revision_items(user_id),
            "preferences": self.get_user_preferences(user_id),
            "consent": self.get_user_consent(user_id),
            "feedback": self.list_beta_feedback(user_id),
        }

    def delete_user_account(self, user_id: str) -> int:
        docs = self.list_documents(user_id)
        storage_paths = [d["storage_path"] for d in docs if d.get("storage_path")]
        if storage_paths:
            try:
                self.client.storage.from_(self.bucket).remove(storage_paths)
            except Exception:
                pass
        for table in (
            "beta_feedback",
            "ai_usage_logs",
            "user_consents",
            "user_preferences",
            "revision_items",
            "question_reports",
            "quiz_attempts",
            "quiz_questions",
            "quizzes",
            "qa_messages",
            "document_chunks",
            "ingestion_jobs",
            "documents",
        ):
            self.client.table(table).delete().eq("user_id", user_id).execute()
        return len(docs)

    def list_shared_quiz_attempts(self, quiz_id: str, limit: int = 25) -> list[dict[str, Any]]:
        res = (
            self.client.table("quiz_attempts")
            .select("taker_name, score, total_questions, created_at")
            .eq("quiz_id", quiz_id)
            .eq("is_shared_submission", True)
            .execute()
        )
        rows = res.data or []
        rows.sort(key=lambda r: (-int(r["score"]), str(r["created_at"])))
        return rows[:limit]

    def create_waitlist_signup(
        self,
        email: str,
        name: str | None = None,
        college: str | None = None,
        referral_code: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        norm_email = email.strip().lower()
        existing = (
            self.client.table("waitlist_signups")
            .select("*")
            .eq("email", norm_email)
            .limit(1)
            .execute()
        )
        if existing.data:
            return existing.data[0], True
        row = {
            "id": str(uuid4()),
            "email": norm_email,
            "name": name.strip() if name else None,
            "college": college.strip() if college else None,
            "referral_code": referral_code.strip().upper() if referral_code else None,
            "confirmed_age_18_plus": True,
        }
        res = self.client.table("waitlist_signups").insert(row).execute()
        return res.data[0], False

    def get_launch_metrics(self) -> dict[str, Any]:
        waitlist_rows = self.client.table("waitlist_signups").select("referral_code").execute().data or []
        quiz_count = len(self.client.table("quizzes").select("id").execute().data or [])
        shared_count = len(
            self.client.table("quiz_attempts")
            .select("id")
            .eq("is_shared_submission", True)
            .execute()
            .data
            or []
        )
        total_q = len(self.client.table("quiz_questions").select("id").execute().data or [])
        total_reports = len(self.client.table("question_reports").select("id").execute().data or [])
        referral_counts: dict[str, int] = {}
        for row in waitlist_rows:
            code = row.get("referral_code")
            if code:
                referral_counts[str(code)] = referral_counts.get(str(code), 0) + 1
        return {
            "waitlist_count": len(waitlist_rows),
            "total_quizzes_created": quiz_count,
            "total_shared_submissions": shared_count,
            "reported_rate_pct": round((total_reports / total_q) * 100.0, 1) if total_q > 0 else 0.0,
            "referral_counts": referral_counts,
        }


class InMemoryDataStore:
    """Thread-safe in-memory store with strict user isolation (for tests & local demo)."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._files: dict[str, bytes] = {}
        self._documents: dict[str, dict[str, Any]] = {}
        self._jobs: dict[str, dict[str, Any]] = {}
        self._chunks: list[dict[str, Any]] = []
        self._qa: list[dict[str, Any]] = []
        self._quizzes: dict[str, dict[str, Any]] = {}
        self._quiz_questions: list[dict[str, Any]] = []
        self._quiz_attempts: list[dict[str, Any]] = []
        self._question_reports: list[dict[str, Any]] = []
        self._revision_items: dict[tuple[str, str], dict[str, Any]] = {}
        self._preferences: dict[str, dict[str, Any]] = {}
        self._ai_usage: list[dict[str, Any]] = []
        self._consents: dict[str, dict[str, Any]] = {}
        self._feedback: list[dict[str, Any]] = []
        self._waitlist: dict[str, dict[str, Any]] = {}

    def upload_file(self, storage_path: str, payload: bytes, content_type: str = "application/pdf") -> None:
        with self._lock:
            self._files[storage_path] = payload

    def download_file(self, storage_path: str) -> bytes:
        with self._lock:
            if storage_path not in self._files:
                raise DataStoreError(f"File not found: {storage_path}")
            return self._files[storage_path]

    def delete_file(self, storage_path: str) -> None:
        with self._lock:
            self._files.pop(storage_path, None)

    def create_document(
        self,
        document_id: str,
        user_id: str,
        filename: str,
        storage_path: str,
        file_size_bytes: int,
    ) -> dict[str, Any]:
        now = _now_iso()
        doc = {
            "id": document_id,
            "user_id": user_id,
            "filename": filename,
            "storage_path": storage_path,
            "file_size_bytes": file_size_bytes,
            "page_count": 0,
            "chunk_count": 0,
            "status": "queued",
            "error_message": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._documents[document_id] = doc
        return dict(doc)

    def list_documents(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            docs = [dict(d) for d in self._documents.values() if d["user_id"] == user_id]
        return sorted(docs, key=lambda item: item["created_at"], reverse=True)

    def get_document(self, user_id: str, document_id: str) -> dict[str, Any] | None:
        with self._lock:
            doc = self._documents.get(document_id)
            if not doc or doc["user_id"] != user_id:
                return None
            return dict(doc)

    def update_document(
        self,
        user_id: str,
        document_id: str,
        fields: dict[str, Any],
    ) -> dict[str, Any] | None:
        with self._lock:
            doc = self._documents.get(document_id)
            if not doc or doc["user_id"] != user_id:
                return None
            doc.update(fields)
            doc["updated_at"] = _now_iso()
            return dict(doc)

    def delete_document(self, user_id: str, document_id: str) -> bool:
        with self._lock:
            doc = self._documents.get(document_id)
            if not doc or doc["user_id"] != user_id:
                return False
            self._documents.pop(document_id, None)
            self._files.pop(doc["storage_path"], None)
            self._chunks = [
                c for c in self._chunks if not (c["document_id"] == document_id and c["user_id"] == user_id)
            ]
            return True

    def create_job(self, job_id: str, document_id: str, user_id: str) -> dict[str, Any]:
        now = _now_iso()
        job = {
            "id": job_id,
            "document_id": document_id,
            "user_id": user_id,
            "status": "queued",
            "attempts": 0,
            "error_message": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._jobs[job_id] = job
        return dict(job)

    def get_job(self, user_id: str, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["user_id"] != user_id:
                return None
            return dict(job)

    def update_job(self, user_id: str, job_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["user_id"] != user_id:
                return None
            job.update(fields)
            job["updated_at"] = _now_iso()
            return dict(job)

    def replace_document_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: list[dict[str, Any]],
    ) -> int:
        with self._lock:
            self._chunks = [
                c for c in self._chunks if not (c["document_id"] == document_id and c["user_id"] == user_id)
            ]
            for chunk in chunks:
                self._chunks.append(
                    {
                        "id": str(uuid4()),
                        "document_id": document_id,
                        "user_id": user_id,
                        "page_number": int(chunk["page_number"]),
                        "chunk_index": int(chunk["chunk_index"]),
                        "content": chunk["content"],
                        "embedding": list(chunk["embedding"]),
                    }
                )
        return len(chunks)

    def search_chunks(
        self,
        user_id: str,
        query_embedding: list[float],
        document_id: str | None = None,
        top_k: int = 5,
        threshold: float = 0.2,
    ) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        with self._lock:
            for chunk in self._chunks:
                if chunk["user_id"] != user_id:
                    continue
                if document_id and chunk["document_id"] != document_id:
                    continue
                doc = self._documents.get(chunk["document_id"])
                if not doc or doc["user_id"] != user_id:
                    continue
                score = cosine_similarity(query_embedding, chunk["embedding"])
                if score >= threshold:
                    matches.append(
                        {
                            "chunk_id": chunk["id"],
                            "document_id": chunk["document_id"],
                            "filename": doc["filename"],
                            "page_number": chunk["page_number"],
                            "chunk_index": chunk["chunk_index"],
                            "content": chunk["content"],
                            "similarity": round(float(score), 4),
                        }
                    )
        matches.sort(key=lambda item: item["similarity"], reverse=True)
        return matches[:top_k]

    def create_qa_message(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        msg = {
            "id": record.get("id", str(uuid4())),
            "user_id": user_id,
            "document_id": record.get("document_id"),
            "question": record["question"],
            "answer": record["answer"],
            "found": bool(record["found"]),
            "citations": list(record.get("citations", [])),
            "model": record.get("model"),
            "created_at": _now_iso(),
        }
        with self._lock:
            self._qa.append(msg)
        return dict(msg)

    def list_qa_messages(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(m) for m in self._qa if m["user_id"] == user_id]
        items.sort(key=lambda item: item["created_at"], reverse=True)
        return items[:limit]

    def list_document_chunks(self, user_id: str, document_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                {
                    "id": c["id"],
                    "document_id": c["document_id"],
                    "page_number": c["page_number"],
                    "chunk_index": c["chunk_index"],
                    "content": c["content"],
                }
                for c in self._chunks
                if c["user_id"] == user_id and c["document_id"] == document_id
            ]
        items.sort(key=lambda item: (item["page_number"], item["chunk_index"]))
        return items

    def create_quiz(
        self,
        user_id: str,
        document_id: str | None,
        title: str,
        topic: str,
        questions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        quiz_id = str(uuid4())
        quiz = {
            "id": quiz_id,
            "user_id": user_id,
            "document_id": document_id,
            "title": title,
            "topic": topic,
            "share_token": None,
            "created_at": _now_iso(),
        }
        saved_questions = []
        with self._lock:
            self._quizzes[quiz_id] = quiz
            for q in questions:
                q_row = {
                    "id": str(uuid4()),
                    "quiz_id": quiz_id,
                    "user_id": user_id,
                    "question_index": int(q["question_index"]),
                    "question_text": q["question_text"],
                    "options": list(q["options"]),
                    "correct_index": int(q["correct_index"]),
                    "explanation": q["explanation"],
                    "topic": q["topic"],
                    "source_page": int(q["source_page"]),
                    "source_filename": q.get("source_filename", ""),
                }
                self._quiz_questions.append(q_row)
                saved_questions.append(dict(q_row))
        saved_questions.sort(key=lambda item: item["question_index"])
        return {**quiz, "questions": saved_questions}

    def list_quizzes(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            quizzes = [dict(q) for q in self._quizzes.values() if q["user_id"] == user_id]
            quizzes.sort(key=lambda item: item["created_at"], reverse=True)
            output = []
            for quiz in quizzes:
                qid = quiz["id"]
                q_count = sum(1 for q in self._quiz_questions if q["quiz_id"] == qid and q["user_id"] == user_id)
                attempts = [
                    a for a in self._quiz_attempts
                    if a["quiz_id"] == qid and a.get("user_id") == user_id and not a.get("is_shared_submission")
                ]
                attempts.sort(key=lambda item: item["created_at"], reverse=True)
                latest = attempts[0] if attempts else None
                output.append(
                    {
                        **quiz,
                        "question_count": q_count,
                        "latest_score": latest["score"] if latest else None,
                        "latest_total": latest["total_questions"] if latest else None,
                    }
                )
        return output

    def get_quiz_with_questions(self, user_id: str, quiz_id: str) -> dict[str, Any] | None:
        with self._lock:
            quiz = self._quizzes.get(quiz_id)
            if not quiz or quiz["user_id"] != user_id:
                return None
            reported_ids = {
                r["question_id"]
                for r in self._question_reports
                if r["quiz_id"] == quiz_id and r["user_id"] == user_id
            }
            questions = [
                {**dict(q), "reported": q["id"] in reported_ids}
                for q in self._quiz_questions
                if q["quiz_id"] == quiz_id and q["user_id"] == user_id
            ]
        questions.sort(key=lambda item: item["question_index"])
        return {**dict(quiz), "questions": questions}

    def set_quiz_share_token(self, user_id: str, quiz_id: str, share_token: str) -> dict[str, Any] | None:
        with self._lock:
            quiz = self._quizzes.get(quiz_id)
            if not quiz or quiz["user_id"] != user_id:
                return None
            quiz["share_token"] = share_token
            return dict(quiz)

    def get_shared_quiz_by_token(self, share_token: str) -> dict[str, Any] | None:
        with self._lock:
            quiz = next((q for q in self._quizzes.values() if q.get("share_token") == share_token), None)
            if not quiz:
                return None
            questions = [dict(q) for q in self._quiz_questions if q["quiz_id"] == quiz["id"]]
        questions.sort(key=lambda item: item["question_index"])
        return {**dict(quiz), "questions": questions}

    def create_quiz_attempt(self, record: dict[str, Any]) -> dict[str, Any]:
        attempt = {
            "id": record.get("id", str(uuid4())),
            "quiz_id": record["quiz_id"],
            "user_id": record.get("user_id"),
            "taker_name": record.get("taker_name"),
            "is_shared_submission": bool(record.get("is_shared_submission", False)),
            "answers": list(record["answers"]),
            "score": int(record["score"]),
            "total_questions": int(record["total_questions"]),
            "topic_scores": dict(record.get("topic_scores", {})),
            "created_at": record.get("created_at") or _now_iso(),
        }
        with self._lock:
            self._quiz_attempts.append(attempt)
        return dict(attempt)

    def list_quiz_attempts(self, user_id: str, quiz_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                dict(a)
                for a in self._quiz_attempts
                if a.get("user_id") == user_id
                and not a.get("is_shared_submission")
                and (quiz_id is None or a["quiz_id"] == quiz_id)
            ]
        items.sort(key=lambda item: item["created_at"], reverse=True)
        return items

    def create_question_report(
        self,
        user_id: str,
        quiz_id: str,
        question_id: str,
        reason: str,
        details: str | None = None,
    ) -> dict[str, Any]:
        report = {
            "id": str(uuid4()),
            "question_id": question_id,
            "quiz_id": quiz_id,
            "user_id": user_id,
            "reason": reason,
            "details": details,
            "status": "open",
            "created_at": _now_iso(),
        }
        with self._lock:
            self._question_reports.append(report)
        return dict(report)

    def list_question_reports(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(r) for r in self._question_reports if r["user_id"] == user_id]
        items.sort(key=lambda item: item["created_at"], reverse=True)
        return items

    def count_user_questions(self, user_id: str) -> int:
        with self._lock:
            return sum(1 for q in self._quiz_questions if q["user_id"] == user_id)

    def get_revision_item(self, user_id: str, topic: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._revision_items.get((user_id, topic))
            return dict(item) if item else None

    def upsert_revision_item(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        key = (user_id, record["topic"])
        now = _now_iso()
        with self._lock:
            existing = self._revision_items.get(key)
            item = {
                "id": existing["id"] if existing else str(uuid4()),
                "user_id": user_id,
                "document_id": record.get("document_id"),
                "topic": record["topic"],
                "repetitions": int(record["repetitions"]),
                "interval_days": float(record["interval_days"]),
                "ease_factor": float(record["ease_factor"]),
                "last_result": record["last_result"],
                "times_correct": int(record["times_correct"]),
                "times_wrong": int(record["times_wrong"]),
                "last_reviewed_at": record["last_reviewed_at"],
                "next_review_at": record["next_review_at"],
                "updated_at": now,
            }
            self._revision_items[key] = item
        return dict(item)

    def list_revision_items(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(item) for (uid, _), item in self._revision_items.items() if uid == user_id]
        items.sort(key=lambda item: item["next_review_at"])
        return items

    def get_user_preferences(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            pref = self._preferences.get(user_id)
            return dict(pref) if pref else None

    def upsert_user_preferences(self, user_id: str, record: dict[str, Any]) -> dict[str, Any]:
        pref = {
            "user_id": user_id,
            "email": record.get("email"),
            "email_reminders_enabled": bool(record["email_reminders_enabled"]),
            "reminder_frequency": record["reminder_frequency"],
            "preferred_hour_utc": int(record["preferred_hour_utc"]),
            "updated_at": _now_iso(),
        }
        with self._lock:
            self._preferences[user_id] = pref
        return dict(pref)

    def record_ai_usage(
        self,
        user_id: str,
        feature: str,
        provider: str,
        estimated_cost_usd: float,
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "user_id": user_id,
            "feature": feature,
            "provider": provider,
            "estimated_cost_usd": float(estimated_cost_usd),
            "created_at": _now_iso(),
        }
        with self._lock:
            self._ai_usage.append(row)
        return dict(row)

    def get_user_daily_ai_usage(self, user_id: str, day_start_iso: str) -> int:
        with self._lock:
            return sum(
                1
                for r in self._ai_usage
                if r["user_id"] == user_id and r["created_at"] >= day_start_iso
            )

    def get_monthly_ai_usage(self, month_start_iso: str) -> tuple[int, float]:
        with self._lock:
            rows = [r for r in self._ai_usage if r["created_at"] >= month_start_iso]
        total_cost = sum(float(r.get("estimated_cost_usd", 0.0)) for r in rows)
        return len(rows), total_cost

    def get_user_consent(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._consents.get(user_id)
            return dict(row) if row else None

    def upsert_user_consent(
        self,
        user_id: str,
        email: str | None,
        policy_version: str,
    ) -> dict[str, Any]:
        row = {
            "user_id": user_id,
            "email": email,
            "confirmed_age_18_plus": True,
            "accepted_privacy_policy": True,
            "policy_version": policy_version,
            "accepted_at": _now_iso(),
        }
        with self._lock:
            self._consents[user_id] = row
        return dict(row)

    def create_beta_feedback(
        self,
        user_id: str,
        email: str | None,
        category: str,
        message: str,
        page_path: str | None = None,
    ) -> dict[str, Any]:
        row = {
            "id": str(uuid4()),
            "user_id": user_id,
            "email": email,
            "category": category,
            "message": message,
            "page_path": page_path,
            "status": "open",
            "created_at": _now_iso(),
        }
        with self._lock:
            self._feedback.append(row)
        return dict(row)

    def list_beta_feedback(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [dict(r) for r in self._feedback if r["user_id"] == user_id]
        items.sort(key=lambda item: item["created_at"], reverse=True)
        return items

    def export_user_data(self, user_id: str) -> dict[str, Any]:
        return {
            "exported_at": _now_iso(),
            "user_id": user_id,
            "documents": self.list_documents(user_id),
            "qa_messages": self.list_qa_messages(user_id, limit=500),
            "quizzes": self.list_quizzes(user_id),
            "quiz_attempts": self.list_quiz_attempts(user_id),
            "question_reports": self.list_question_reports(user_id),
            "revision_items": self.list_revision_items(user_id),
            "preferences": self.get_user_preferences(user_id),
            "consent": self.get_user_consent(user_id),
            "feedback": self.list_beta_feedback(user_id),
        }

    def delete_user_account(self, user_id: str) -> int:
        with self._lock:
            docs = [d for d in self._documents.values() if d["user_id"] == user_id]
            doc_ids = {d["id"] for d in docs}
            for d in docs:
                self._files.pop(d["storage_path"], None)
                self._documents.pop(d["id"], None)
            self._chunks = [c for c in self._chunks if c["user_id"] != user_id]
            self._jobs = {k: v for k, v in self._jobs.items() if v["user_id"] != user_id and v["document_id"] not in doc_ids}
            self._qa = [m for m in self._qa if m["user_id"] != user_id]
            quiz_ids = {q["id"] for q in self._quizzes.values() if q["user_id"] == user_id}
            self._quizzes = {k: v for k, v in self._quizzes.items() if v["user_id"] != user_id}
            self._quiz_questions = [q for q in self._quiz_questions if q["user_id"] != user_id]
            self._quiz_attempts = [a for a in self._quiz_attempts if a.get("user_id") != user_id and a["quiz_id"] not in quiz_ids]
            self._question_reports = [r for r in self._question_reports if r["user_id"] != user_id]
            self._revision_items = {k: v for k, v in self._revision_items.items() if k[0] != user_id}
            self._preferences.pop(user_id, None)
            self._consents.pop(user_id, None)
            self._ai_usage = [r for r in self._ai_usage if r["user_id"] != user_id]
            self._feedback = [r for r in self._feedback if r["user_id"] != user_id]
        return len(docs)

    def list_shared_quiz_attempts(self, quiz_id: str, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                {
                    "taker_name": a.get("taker_name") or "Friend",
                    "score": int(a["score"]),
                    "total_questions": int(a["total_questions"]),
                    "created_at": str(a["created_at"]),
                }
                for a in self._quiz_attempts
                if a["quiz_id"] == quiz_id and a.get("is_shared_submission")
            ]
        rows.sort(key=lambda r: (-int(r["score"]), r["created_at"]))
        return rows[:limit]

    def create_waitlist_signup(
        self,
        email: str,
        name: str | None = None,
        college: str | None = None,
        referral_code: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        norm_email = email.strip().lower()
        with self._lock:
            if norm_email in self._waitlist:
                return dict(self._waitlist[norm_email]), True
            row = {
                "id": str(uuid4()),
                "email": norm_email,
                "name": name.strip() if name else None,
                "college": college.strip() if college else None,
                "referral_code": referral_code.strip().upper() if referral_code else None,
                "confirmed_age_18_plus": True,
                "created_at": _now_iso(),
            }
            self._waitlist[norm_email] = row
        return dict(row), False

    def get_launch_metrics(self) -> dict[str, Any]:
        with self._lock:
            referral_counts: dict[str, int] = {}
            for row in self._waitlist.values():
                code = row.get("referral_code")
                if code:
                    referral_counts[str(code)] = referral_counts.get(str(code), 0) + 1
            total_q = len(self._quiz_questions)
            total_reports = len(self._question_reports)
            shared_count = sum(1 for a in self._quiz_attempts if a.get("is_shared_submission"))
            return {
                "waitlist_count": len(self._waitlist),
                "total_quizzes_created": len(self._quizzes),
                "total_shared_submissions": shared_count,
                "reported_rate_pct": round((total_reports / total_q) * 100.0, 1) if total_q > 0 else 0.0,
                "referral_counts": referral_counts,
            }


def build_store(settings: Settings) -> DataStore:
    if settings.app_store == "memory":
        return InMemoryDataStore()
    if settings.app_store == "supabase":
        return SupabaseDataStore(settings)
    raise DataStoreError(f"Unsupported APP_STORE '{settings.app_store}'. Use 'supabase' or 'memory'.")
