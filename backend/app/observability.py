"""Optional Sentry error tracking and structured logging (Phase 4, Step 13)."""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings

logger = logging.getLogger("study_coach.api")
_SENTRY_ENABLED = False


def init_error_tracking(settings: Settings) -> str:
    """Initialize Sentry when SENTRY_DSN is set and sentry-sdk is installed."""
    global _SENTRY_ENABLED

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if not settings.sentry_dsn:
        _SENTRY_ENABLED = False
        return "logging"

    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.app_env,
            traces_sample_rate=0.1,
            send_default_pii=False,
        )
        _SENTRY_ENABLED = True
        logger.info("Sentry error tracking enabled (env=%s).", settings.app_env)
        return "sentry"
    except ImportError:
        _SENTRY_ENABLED = False
        logger.warning(
            "SENTRY_DSN is set, but sentry-sdk is not installed. Falling back to structured logging."
        )
        return "logging"


def capture_exception(exc: Exception, context: dict[str, Any] | None = None) -> None:
    """Report an exception to structured logs and Sentry (when enabled)."""
    logger.exception("Captured exception (context=%s): %s", context or {}, exc)
    if _SENTRY_ENABLED:
        try:
            import sentry_sdk

            sentry_sdk.capture_exception(exc)
        except Exception:
            pass
