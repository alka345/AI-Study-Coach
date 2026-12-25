"""Daily per-user AI limits, monthly spending cap, and safe load-test stub (Phase 4, Steps 12 & 15)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.config import Settings
from app.services.store import DataStore


class RateLimitExceededError(RuntimeError):
    """Raised when a user hits their daily AI limit or the app hits its monthly cap."""

    def __init__(self, message: str, retry_after_seconds: int = 3600) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


def _seconds_until_utc_midnight(now: datetime) -> int:
    next_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    seconds_passed = int((now - next_midnight).total_seconds())
    return max(60, 86400 - seconds_passed)


def check_ai_quota(user_id: str, store: DataStore, settings: Settings, now: datetime | None = None) -> dict[str, Any]:
    """Enforce daily per-user AI limit and global monthly call/budget cap."""
    current = now or datetime.now(timezone.utc)
    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    month_start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

    used_today = store.get_user_daily_ai_usage(user_id, day_start)
    if used_today >= settings.daily_ai_limit_per_user:
        raise RateLimitExceededError(
            f"Daily AI limit reached ({used_today}/{settings.daily_ai_limit_per_user} requests today). "
            "Your quota resets at 00:00 UTC.",
            retry_after_seconds=_seconds_until_utc_midnight(current),
        )

    monthly_calls, monthly_cost = store.get_monthly_ai_usage(month_start)
    if monthly_calls >= settings.monthly_ai_call_cap:
        raise RateLimitExceededError(
            "Monthly AI request cap reached. Please try again next month.",
            retry_after_seconds=3600,
        )
    if monthly_cost >= settings.monthly_ai_budget_usd:
        raise RateLimitExceededError(
            "Monthly AI spending cap reached. Please try again later.",
            retry_after_seconds=3600,
        )

    return {
        "used_today": used_today,
        "daily_limit": settings.daily_ai_limit_per_user,
        "remaining_today": max(0, settings.daily_ai_limit_per_user - used_today),
        "monthly_calls": monthly_calls,
        "monthly_cap": settings.monthly_ai_call_cap,
        "monthly_cost_usd": round(monthly_cost, 4),
        "monthly_budget_usd": round(settings.monthly_ai_budget_usd, 2),
    }


def record_ai_call(user_id: str, feature: str, store: DataStore, settings: Settings) -> None:
    """Persist one AI call for quota & spending tracking."""
    store.record_ai_usage(
        user_id=user_id,
        feature=feature,
        provider="fake" if settings.fake_ai_mode else settings.llm_provider,
        estimated_cost_usd=0.0 if settings.fake_ai_mode else settings.estimated_cost_per_ai_call_usd,
    )


def get_usage_summary(user_id: str, store: DataStore, settings: Settings, now: datetime | None = None) -> dict[str, Any]:
    """Return non-throwing quota snapshot for the student's dashboard."""
    current = now or datetime.now(timezone.utc)
    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    month_start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    used_today = store.get_user_daily_ai_usage(user_id, day_start)
    monthly_calls, monthly_cost = store.get_monthly_ai_usage(month_start)
    return {
        "used_today": used_today,
        "daily_limit": settings.daily_ai_limit_per_user,
        "remaining_today": max(0, settings.daily_ai_limit_per_user - used_today),
        "monthly_calls": monthly_calls,
        "monthly_cap": settings.monthly_ai_call_cap,
        "monthly_cost_usd": round(monthly_cost, 4),
        "monthly_budget_usd": round(settings.monthly_ai_budget_usd, 2),
        "fake_ai_mode": settings.fake_ai_mode,
    }


def fake_llm_caller(messages: list[dict[str, str]], settings: Settings) -> str:
    """Deterministic fake LLM reply ONLY for non-production load testing (Step 15)."""
    system_prompt = messages[0]["content"] if messages else ""
    if "JSON" in system_prompt and "options" in system_prompt:
        payload = {
            "title": "Load Test Control Systems Quiz",
            "questions": [
                {
                    "question": f"[Load Test Q{i}] Which condition ensures closed-loop stability?",
                    "options": ["Poles in LHP", "Poles in RHP", "Zero gain", "Infinite delay"],
                    "correct_index": 0,
                    "explanation": "A linear time-invariant system is stable when all poles lie in the left half-plane.",
                    "topic": f"Stability Topic {i}",
                    "source_page": 1,
                }
                for i in range(1, 6)
            ],
        }
        return json.dumps(payload)
    return "Load test response grounded in your study notes. [Page 1]"
