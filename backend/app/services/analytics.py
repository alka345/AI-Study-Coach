"""Weak-topic dashboard analytics & email reminder preview (Phase 3, Step 11)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.services.spaced_repetition import split_revise_today


def _to_date_str(iso_ts: str | None) -> str:
    if not iso_ts:
        return datetime.now(timezone.utc).date().isoformat()
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return dt.date().isoformat()
    except ValueError:
        return iso_ts[:10]


def _compute_streak_days(activity_dates: set[str], today: datetime | None = None) -> int:
    if not activity_dates:
        return 0
    ref = (today or datetime.now(timezone.utc)).date()
    # Allow streak to continue if user studied today or yesterday
    if ref.isoformat() in activity_dates:
        cursor = ref
    elif (ref - timedelta(days=1)).isoformat() in activity_dates:
        cursor = ref - timedelta(days=1)
    else:
        return 0

    streak = 0
    while cursor.isoformat() in activity_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def build_dashboard_summary(
    documents: list[dict[str, Any]],
    quizzes: list[dict[str, Any]],
    attempts: list[dict[str, Any]],
    revision_items: list[dict[str, Any]],
    reports: list[dict[str, Any]],
    total_questions_generated: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Compute weak topics, score by topic over time, streak, and report rate."""
    total_attempts = len(attempts)
    if total_attempts > 0:
        avg_pct = sum(
            (int(a["score"]) / int(a["total_questions"])) * 100.0
            for a in attempts
            if int(a["total_questions"]) > 0
        ) / total_attempts
    else:
        avg_pct = 0.0

    topic_totals: dict[str, dict[str, int]] = {}
    score_over_time: list[dict[str, Any]] = []
    activity_dates: set[str] = set()

    for attempt in sorted(attempts, key=lambda a: str(a.get("created_at", ""))):
        date_str = _to_date_str(attempt.get("created_at"))
        activity_dates.add(date_str)
        topic_scores = attempt.get("topic_scores") or {}
        for topic, stats in topic_scores.items():
            correct = int(stats.get("correct", 0))
            total = int(stats.get("total", 0))
            if total <= 0:
                continue
            bucket = topic_totals.setdefault(topic, {"correct": 0, "total": 0})
            bucket["correct"] += correct
            bucket["total"] += total
            score_over_time.append(
                {
                    "date": date_str,
                    "topic": topic,
                    "score": correct,
                    "total": total,
                    "percentage": round((correct / total) * 100.0, 1),
                }
            )

    for item in revision_items:
        activity_dates.add(_to_date_str(item.get("last_reviewed_at")))

    breakdown: list[dict[str, Any]] = []
    for topic, stats in topic_totals.items():
        pct = round((stats["correct"] / stats["total"]) * 100.0, 1)
        if pct < 60.0:
            status = "weak"
        elif pct < 80.0:
            status = "improving"
        else:
            status = "strong"
        breakdown.append(
            {
                "topic": topic,
                "correct": stats["correct"],
                "total": stats["total"],
                "accuracy_pct": pct,
                "status": status,
            }
        )

    breakdown.sort(key=lambda item: (item["accuracy_pct"], -item["total"], item["topic"]))
    weak_topics = [item for item in breakdown if item["status"] == "weak"]

    revise_state = split_revise_today(revision_items, now=now)
    reported_count = len(reports)
    reported_rate = (
        round((reported_count / total_questions_generated) * 100.0, 1)
        if total_questions_generated > 0
        else 0.0
    )

    return {
        "total_documents": len(documents),
        "total_quizzes": len(quizzes),
        "total_attempts": total_attempts,
        "average_score_pct": round(avg_pct, 1),
        "streak_days": _compute_streak_days(activity_dates, today=now),
        "due_revisions_count": revise_state["due_count"],
        "reported_questions_count": reported_count,
        "total_questions_generated": total_questions_generated,
        "reported_rate_pct": reported_rate,
        "weak_topics": weak_topics,
        "topic_breakdown": breakdown,
        "score_over_time": score_over_time,
    }


def build_reminder_preview(
    preferences: dict[str, Any],
    revision_items: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Generate a preview of the student's reminder email (honoring opt-out)."""
    enabled = bool(preferences.get("email_reminders_enabled", True))
    frequency = preferences.get("reminder_frequency", "daily")
    email = preferences.get("email")

    revise_state = split_revise_today(revision_items, now=now)
    due_topics = [item["topic"] for item in revise_state["due_items"][:5]]

    if not enabled or frequency == "off":
        return {
            "will_send": False,
            "recipient": email,
            "subject": "Email reminders are turned off",
            "body": "You have opted out of email reminders. Re-enable them anytime in your settings.",
            "due_topics": due_topics,
        }

    if due_topics:
        topic_list = "\n".join(f"- {topic}" for topic in due_topics)
        body = (
            "Hi! Here is your short GATE EE revision list for today:\n\n"
            f"{topic_list}\n\n"
            "Open AI Study Coach -> Revise Today to finish in 5 minutes.\n\n"
            "You can opt out anytime from Progress & Reminders."
        )
        subject = f"Revise {len(due_topics)} due topic(s) today — AI Study Coach"
    else:
        body = (
            "Great job — you have no overdue topics right now! "
            "Take a quick 5-question quiz on your Control Systems notes to keep your streak going.\n\n"
            "You can opt out anytime from Progress & Reminders."
        )
        subject = "Keep your study streak going — AI Study Coach"

    return {
        "will_send": bool(email),
        "recipient": email,
        "subject": subject,
        "body": body,
        "due_topics": due_topics,
    }
