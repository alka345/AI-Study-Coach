"""Pydantic schemas for AI Study Coach API (Phases 2 & 3)."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


DocumentStatus = Literal["queued", "processing", "ready", "failed"]
ReminderFrequency = Literal["daily", "every_2_days", "weekly", "off"]
ReviewRating = Literal["missed", "hard", "good", "easy"]


class UserProfileResponse(BaseModel):
    id: str
    email: str | None = None
    name: str | None = None
    picture: str | None = None


class DocumentResponse(BaseModel):
    id: str
    user_id: str
    filename: str
    file_size_bytes: int
    page_count: int = 0
    chunk_count: int = 0
    status: DocumentStatus
    error_message: str | None = None
    created_at: str
    updated_at: str


class JobResponse(BaseModel):
    id: str
    document_id: str
    user_id: str
    status: DocumentStatus
    attempts: int = 0
    error_message: str | None = None
    created_at: str
    updated_at: str


class UploadDocumentResponse(BaseModel):
    document: DocumentResponse
    job: JobResponse
    queue_mode: str


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    document_id: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class SearchResultItem(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    page_number: int
    chunk_index: int
    content: str
    similarity: float


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResultItem]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    document_id: str | None = None
    top_k: int | None = Field(default=None, ge=1, le=10)


class Citation(BaseModel):
    document_id: str
    filename: str
    page_number: int
    excerpt: str
    similarity: float


class AskResponse(BaseModel):
    id: str
    question: str
    answer: str
    found: bool
    citations: list[Citation]
    model: str | None = None
    created_at: str


class QAHistoryItem(BaseModel):
    id: str
    document_id: str | None = None
    question: str
    answer: str
    found: bool
    citations: list[Citation]
    model: str | None = None
    created_at: str


# --- Phase 3: Step 8 — Auto Quiz & Reporting ---

class GenerateQuizRequest(BaseModel):
    document_id: str
    topic: str | None = Field(default=None, max_length=120)
    num_questions: int = Field(default=5, ge=1, le=10)


class QuizQuestionResponse(BaseModel):
    id: str
    question_index: int
    question_text: str
    options: list[str]
    topic: str
    source_page: int
    source_filename: str = ""
    correct_index: int | None = None
    explanation: str | None = None
    reported: bool = False


class QuizSummaryResponse(BaseModel):
    id: str
    document_id: str | None = None
    title: str
    topic: str
    question_count: int
    share_token: str | None = None
    latest_score: int | None = None
    latest_total: int | None = None
    created_at: str


class QuizDetailResponse(BaseModel):
    id: str
    document_id: str | None = None
    title: str
    topic: str
    share_token: str | None = None
    created_at: str
    questions: list[QuizQuestionResponse]


class SubmitQuizRequest(BaseModel):
    answers: list[int] = Field(..., min_length=1)
    taker_name: str | None = Field(default=None, max_length=80)


class QuestionResultItem(BaseModel):
    question_id: str
    question_index: int
    selected_index: int
    correct_index: int
    is_correct: bool
    explanation: str
    topic: str
    source_page: int
    source_filename: str = ""


class QuizAttemptResponse(BaseModel):
    id: str
    quiz_id: str
    score: int
    total_questions: int
    percentage: float
    topic_scores: dict[str, dict[str, int]]
    results: list[QuestionResultItem]
    created_at: str


class ReportQuestionRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=120)
    details: str | None = Field(default=None, max_length=500)


class QuestionReportResponse(BaseModel):
    id: str
    question_id: str
    quiz_id: str
    reason: str
    details: str | None = None
    status: str
    created_at: str


class ShareQuizResponse(BaseModel):
    quiz_id: str
    share_token: str
    share_path: str


# --- Phase 3: Step 9 — TextRank Key-Point Highlights ---

class HighlightSentence(BaseModel):
    index: int
    text: str
    score: float
    rank: int | None = None
    is_highlighted: bool


class PageHighlights(BaseModel):
    page_number: int
    total_sentences: int
    highlighted_count: int
    sentences: list[HighlightSentence]


class DocumentHighlightsResponse(BaseModel):
    document_id: str
    filename: str
    page_count: int
    method: str = "textrank"
    pages: list[PageHighlights]


# --- Phase 3: Step 10 — Revise Today (Spaced Repetition) ---

class RevisionItemResponse(BaseModel):
    id: str
    document_id: str | None = None
    topic: str
    repetitions: int
    interval_days: float
    ease_factor: float
    last_result: ReviewRating
    times_correct: int
    times_wrong: int
    is_due: bool
    status_label: Literal["needs_revision", "reviewing", "mastered"]
    last_reviewed_at: str
    next_review_at: str


class RevisionReviewRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=160)
    rating: ReviewRating
    document_id: str | None = None


class ReviseTodayResponse(BaseModel):
    due_count: int
    due_items: list[RevisionItemResponse]
    upcoming_items: list[RevisionItemResponse]


# --- Phase 3: Step 11 — Weak-Topic Dashboard & Email Reminders ---

class TopicScorePoint(BaseModel):
    date: str
    topic: str
    score: int
    total: int
    percentage: float


class TopicOverview(BaseModel):
    topic: str
    correct: int
    total: int
    accuracy_pct: float
    status: Literal["weak", "improving", "strong"]


class DashboardSummaryResponse(BaseModel):
    total_documents: int
    total_quizzes: int
    total_attempts: int
    average_score_pct: float
    streak_days: int
    due_revisions_count: int
    reported_questions_count: int
    total_questions_generated: int
    reported_rate_pct: float
    weak_topics: list[TopicOverview]
    topic_breakdown: list[TopicOverview]
    score_over_time: list[TopicScorePoint]


class ReminderPreferencesRequest(BaseModel):
    email_reminders_enabled: bool
    reminder_frequency: ReminderFrequency = "daily"
    preferred_hour_utc: int = Field(default=13, ge=0, le=23)


class ReminderPreferencesResponse(BaseModel):
    user_id: str
    email: str | None = None
    email_reminders_enabled: bool
    reminder_frequency: ReminderFrequency
    preferred_hour_utc: int
    updated_at: str


class ReminderPreviewResponse(BaseModel):
    will_send: bool
    recipient: str | None = None
    subject: str
    body: str
    due_topics: list[str]


# --- Phase 4: Production Readiness (AI Usage Caps, DPDP Privacy, Feedback) ---

class UsageSummaryResponse(BaseModel):
    used_today: int
    daily_limit: int
    remaining_today: int
    monthly_calls: int
    monthly_cap: int
    monthly_cost_usd: float
    monthly_budget_usd: float
    fake_ai_mode: bool = False


class ConsentRequest(BaseModel):
    confirmed_age_18_plus: bool
    accepted_privacy_policy: bool
    policy_version: str = Field(default="1.0", max_length=20)


class ConsentResponse(BaseModel):
    user_id: str
    email: str | None = None
    confirmed_age_18_plus: bool
    accepted_privacy_policy: bool
    policy_version: str
    accepted_at: str


class DeleteAccountRequest(BaseModel):
    confirm_text: str = Field(..., min_length=1, max_length=20)


class DeleteAccountResponse(BaseModel):
    deleted: bool
    deleted_documents: int
    message: str


class BetaFeedbackRequest(BaseModel):
    category: Literal["bug", "wrong_answer", "feature", "other"] = "bug"
    message: str = Field(..., min_length=5, max_length=1000)
    page_path: str | None = Field(default=None, max_length=120)


class BetaFeedbackResponse(BaseModel):
    id: str
    category: str
    message: str
    page_path: str | None = None
    status: str
    created_at: str


# --- Phase 6: Launch Month (Leaderboard, Waitlist & Goal Metrics) ---

class LeaderboardEntry(BaseModel):
    rank: int
    taker_name: str
    score: int
    total_questions: int
    percentage: float
    created_at: str


class LeaderboardResponse(BaseModel):
    quiz_id: str
    title: str
    topic: str
    total_submissions: int
    entries: list[LeaderboardEntry]


class WaitlistSignupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    name: str | None = Field(default=None, max_length=80)
    college: str | None = Field(default=None, max_length=120)
    referral_code: str | None = Field(default=None, max_length=40)
    confirmed_age_18_plus: bool


class WaitlistSignupResponse(BaseModel):
    joined: bool
    already_registered: bool = False
    message: str


class LaunchMetricsResponse(BaseModel):
    target_signups: int = 1000
    target_first_quiz_pct: float = 50.0
    target_day7_return_pct: float = 25.0
    target_reported_rate_pct: float = 5.0
    waitlist_count: int
    total_quizzes_created: int
    total_shared_submissions: int
    reported_rate_pct: float
    referral_counts: dict[str, int]
