"""Application configuration loaded from environment variables.

Secret keys are never hardcoded here — put real values in `.env` (local)
or in your hosting provider's environment settings (production).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_env: str
    app_version: str
    frontend_origins: list[str]
    google_client_id: str
    app_store: str
    job_queue_mode: str
    redis_url: str
    redis_queue_name: str
    max_job_retries: int
    supabase_url: str
    supabase_service_role_key: str
    supabase_storage_bucket: str
    llm_provider: str
    groq_api_key: str
    groq_model: str
    groq_base_url: str
    groq_timeout_seconds: float
    groq_max_retries: int
    embedding_provider: str
    embedding_model: str
    embedding_dim: int
    max_upload_bytes: int
    chunk_size_chars: int
    chunk_overlap_chars: int
    rag_top_k: int
    rag_similarity_threshold: float
    daily_ai_limit_per_user: int = 30
    monthly_ai_call_cap: int = 10000
    monthly_ai_budget_usd: float = 50.0
    estimated_cost_per_ai_call_usd: float = 0.002
    sentry_dsn: str = ""
    privacy_policy_version: str = "1.0"
    fake_ai_mode: bool = False
    current_stage: int = 6
    current_stage_name: str = "Launch month"


def get_settings() -> Settings:
    default_origins = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "10"))
    return Settings(
        app_name=os.getenv("APP_NAME", "AI Study Coach API"),
        app_env=os.getenv("APP_ENV", "development"),
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        frontend_origins=_parse_origins(os.getenv("FRONTEND_ORIGINS", default_origins)),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        app_store=os.getenv("APP_STORE", "supabase").strip().lower(),
        job_queue_mode=os.getenv("JOB_QUEUE_MODE", "redis").strip().lower(),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0").strip(),
        redis_queue_name=os.getenv("REDIS_QUEUE_NAME", "study_coach:ingestion_jobs").strip(),
        max_job_retries=int(os.getenv("MAX_JOB_RETRIES", "3")),
        supabase_url=os.getenv("SUPABASE_URL", "").strip().rstrip("/"),
        supabase_service_role_key=os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip(),
        supabase_storage_bucket=os.getenv("SUPABASE_STORAGE_BUCKET", "notes").strip(),
        llm_provider=os.getenv("LLM_PROVIDER", "groq").strip().lower(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
        groq_base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/"),
        groq_timeout_seconds=float(os.getenv("GROQ_TIMEOUT_SECONDS", "25")),
        groq_max_retries=int(os.getenv("GROQ_MAX_RETRIES", "2")),
        embedding_provider=os.getenv("EMBEDDING_PROVIDER", "sentence_transformers").strip().lower(),
        embedding_model=os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip(),
        embedding_dim=int(os.getenv("EMBEDDING_DIM", "384")),
        max_upload_bytes=max_upload_mb * 1024 * 1024,
        chunk_size_chars=int(os.getenv("CHUNK_SIZE_CHARS", "900")),
        chunk_overlap_chars=int(os.getenv("CHUNK_OVERLAP_CHARS", "150")),
        rag_top_k=int(os.getenv("RAG_TOP_K", "5")),
        rag_similarity_threshold=float(os.getenv("RAG_SIMILARITY_THRESHOLD", "0.22")),
        daily_ai_limit_per_user=int(os.getenv("DAILY_AI_LIMIT_PER_USER", "30")),
        monthly_ai_call_cap=int(os.getenv("MONTHLY_AI_CALL_CAP", "10000")),
        monthly_ai_budget_usd=float(os.getenv("MONTHLY_AI_BUDGET_USD", "50.0")),
        estimated_cost_per_ai_call_usd=float(os.getenv("ESTIMATED_COST_PER_AI_CALL_USD", "0.002")),
        sentry_dsn=os.getenv("SENTRY_DSN", "").strip(),
        privacy_policy_version=os.getenv("PRIVACY_POLICY_VERSION", "1.0").strip(),
        fake_ai_mode=os.getenv("FAKE_AI_MODE", "false").strip().lower() in {"1", "true", "yes"}
        and os.getenv("APP_ENV", "development").strip().lower() != "production",
    )
