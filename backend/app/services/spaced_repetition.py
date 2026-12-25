"""Rule-based spaced repetition scheduler for 'Revise today' (Phase 3, Step 10).

Ensures missed/wrong topics ALWAYS return sooner than mastered ones using an
SM-2-inspired interval progression:
- missed -> resets reps=0, ease decreases (min 1.3), returns in 0.25 days (6 hours — due today!)
- hard   -> small step forward (1 day or 1.2x interval)
- good   -> standard step (1 -> 3 -> interval * ease_factor)
- easy   -> accelerated step (4 -> 8 -> interval * ease_factor * 1.3)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def _parse_iso(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    normalized = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_next_schedule(
    existing: dict[str, Any] | None,
    topic: str,
    rating: str,
    document_id: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute the updated spaced repetition record for a topic review."""
    current = now or datetime.now(timezone.utc)
    reps = int(existing.get("repetitions", 0)) if existing else 0
    interval = float(existing.get("interval_days", 1.0)) if existing else 1.0
    ease = float(existing.get("ease_factor", 2.5)) if existing else 2.5
    times_correct = int(existing.get("times_correct", 0)) if existing else 0
    times_wrong = int(existing.get("times_wrong", 0)) if existing else 0
    doc_id = document_id or (existing.get("document_id") if existing else None)

    if rating == "missed":
        reps = 0
        interval = 0.25  # 6 hours — returns sooner than mastered topics
        ease = max(1.3, round(ease - 0.2, 2))
        times_wrong += 1
    elif rating == "hard":
        reps = max(1, reps)
        interval = 1.0 if interval < 1.0 else round(interval * 1.2, 2)
        ease = max(1.3, round(ease - 0.05, 2))
        times_correct += 1
    elif rating == "good":
        if reps == 0:
            interval = 2.0
        elif reps == 1:
            interval = 5.0
        else:
            interval = round(interval * ease, 2)
        reps += 1
        ease = round(min(3.0, ease + 0.05), 2)
        times_correct += 1
    elif rating == "easy":
        if reps == 0:
            interval = 4.0
        elif reps == 1:
            interval = 8.0
        else:
            interval = round(interval * ease * 1.3, 2)
        reps += 1
        ease = round(min(3.2, ease + 0.15), 2)
        times_correct += 1
    else:
        raise ValueError(f"Unsupported review rating: {rating}")

    next_review = current + timedelta(days=interval)

    return {
        "document_id": doc_id,
        "topic": topic.strip()[:160],
        "repetitions": reps,
        "interval_days": interval,
        "ease_factor": ease,
        "last_result": rating,
        "times_correct": times_correct,
        "times_wrong": times_wrong,
        "last_reviewed_at": current.isoformat(),
        "next_review_at": next_review.isoformat(),
    }


def annotate_revision_item(item: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Attach computed `is_due` and `status_label` fields for the UI."""
    current = now or datetime.now(timezone.utc)
    next_dt = _parse_iso(item.get("next_review_at"))
    interval = float(item.get("interval_days", 0.0))
    last_result = item.get("last_result", "missed")
    is_due = next_dt <= current or last_result == "missed"

    if last_result == "missed" or interval < 1.0:
        status_label = "needs_revision"
    elif interval >= 7.0 and int(item.get("repetitions", 0)) >= 2:
        status_label = "mastered"
    else:
        status_label = "reviewing"

    return {
        "id": str(item["id"]),
        "document_id": item.get("document_id"),
        "topic": str(item["topic"]),
        "repetitions": int(item.get("repetitions", 0)),
        "interval_days": round(interval, 2),
        "ease_factor": round(float(item.get("ease_factor", 2.5)), 2),
        "last_result": last_result,
        "times_correct": int(item.get("times_correct", 0)),
        "times_wrong": int(item.get("times_wrong", 0)),
        "is_due": is_due,
        "status_label": status_label,
        "last_reviewed_at": str(item["last_reviewed_at"]),
        "next_review_at": str(item["next_review_at"]),
    }


def split_revise_today(items: list[dict[str, Any]], now: datetime | None = None) -> dict[str, Any]:
    """Return due items (missed / due soonest first) and upcoming items."""
    annotated = [annotate_revision_item(item, now=now) for item in items]
    due = sorted(
        [item for item in annotated if item["is_due"]],
        key=lambda x: (0 if x["last_result"] == "missed" else 1, x["next_review_at"]),
    )
    upcoming = sorted(
        [item for item in annotated if not item["is_due"]],
        key=lambda x: x["next_review_at"],
    )
    return {
        "due_count": len(due),
        "due_items": due,
        "upcoming_items": upcoming,
    }
