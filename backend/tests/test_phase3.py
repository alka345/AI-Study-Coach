"""Phase 3 end-to-end verification tests covering Steps 8, 9, 10, and 11."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.main import create_app
from app.services.store import InMemoryDataStore
from tests.test_phase2 import KeywordTestEmbedder, _make_pdf_bytes


FIVE_PAGE_NOTES = [
    (
        "Routh Hurwitz criterion determines closed loop stability without computing roots. "
        "A closed loop system is stable when all first column entries have the same sign. "
        "Sign changes in the first column equal the number of right half plane poles. "
        "This stability test saves time on high order characteristic polynomials. "
        "Students often sketch a small margin note next to examples."
    ),
    (
        "Bode plot shows magnitude in decibels and phase angle versus frequency. "
        "Magnitude plot uses a logarithmic frequency axis for wide frequency ranges. "
        "Gain crossover frequency occurs where magnitude equals zero decibels. "
        "Phase crossover frequency occurs where phase angle equals minus 180 degrees. "
        "Use graph paper neatly during exam practice."
    ),
    (
        "Nyquist stability criterion maps the right half s plane contour into the GH plane. "
        "Encirclements of the critical point minus one plus j zero determine stability. "
        "The formula N equals P minus Z relates encirclements poles and zeros. "
        "Open loop unstable poles are counted carefully using the Nyquist contour. "
        "Always check arrow direction before counting encirclements."
    ),
    (
        "Root locus plots how closed loop poles move as loop gain K varies. "
        "Root locus branches start at open loop poles and end at open loop zeros. "
        "Breakaway points on the real axis satisfy dK over ds equals zero. "
        "Asymptote angles depend on the difference between poles and zeros. "
        "Keep a pencil handy for sketching locus branches."
    ),
    (
        "PID controller combines proportional integral and derivative control actions. "
        "Integral action eliminates steady state error for a step input signal. "
        "Derivative action adds damping and reduces maximum peak overshoot. "
        "Proportional gain speeds up response time but can reduce stability margin. "
        "Review lab wiring diagrams before final exams."
    ),
]


def _fake_quiz_llm(messages: list[dict[str, str]], settings: Any) -> str:
    payload = {
        "title": "Control Systems Mastery Quiz",
        "questions": [
            {
                "question": "What does a sign change in the first column of a Routh array indicate?",
                "options": [
                    "Zeros at the origin",
                    "Right-half-plane closed-loop poles",
                    "Unit step steady state error",
                    "Increased phase margin",
                ],
                "correct_index": 1,
                "explanation": "Each sign change corresponds to a closed-loop pole in the right half plane.",
                "topic": "Routh Hurwitz",
                "source_page": 1,
            },
            {
                "question": "At the gain crossover frequency on a Bode plot, the magnitude equals:",
                "options": ["0 dB", "-3 dB", "-180 dB", "20 dB"],
                "correct_index": 0,
                "explanation": "Gain crossover occurs where |G(jw)H(jw)| = 1, which is 0 dB.",
                "topic": "Bode Plot",
                "source_page": 2,
            },
            {
                "question": "Which critical point is examined in the Nyquist stability criterion?",
                "options": ["0 + j0", "1 + j0", "-1 + j0", "-1 + j1"],
                "correct_index": 2,
                "explanation": "Encirclements of (-1 + j0) in the GH-plane determine stability.",
                "topic": "Nyquist Criterion",
                "source_page": 3,
            },
            {
                "question": "Where do root locus branches begin as gain K approaches zero?",
                "options": [
                    "Open-loop zeros",
                    "Open-loop poles",
                    "Origin only",
                    "Imaginary axis",
                ],
                "correct_index": 1,
                "explanation": "Branches originate at open-loop poles and terminate at open-loop zeros.",
                "topic": "Root Locus",
                "source_page": 4,
            },
            {
                "question": "Which PID term eliminates steady-state error for a step input?",
                "options": ["Proportional", "Derivative", "Integral", "Feedback sensor"],
                "correct_index": 2,
                "explanation": "Integral action adds a pole at the origin to remove step steady-state error.",
                "topic": "PID Controller",
                "source_page": 5,
            },
        ],
    }
    # Wrap in markdown fences to ensure our parser handles real LLM formatting quirks
    return f"```json\n{json.dumps(payload)}\n```"


def _build_phase3_app():
    app = create_app()
    store = InMemoryDataStore()
    embedder = KeywordTestEmbedder()
    users = {
        "token-alice": AuthenticatedUser(id="google-alice-1", email="alice@gmail.com", name="Alice"),
        "token-bob": AuthenticatedUser(id="google-bob-2", email="bob@gmail.com", name="Bob"),
    }

    def verify(token: str) -> AuthenticatedUser:
        if token not in users:
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Invalid token")
        return users[token]

    app.state.store = store
    app.state.embedder = embedder
    app.state.queue_override = None
    app.state.token_verifier = verify
    app.state.quiz_llm_caller = _fake_quiz_llm
    return app


def _upload_5_page_pdf(client: TestClient, headers: dict[str, str]) -> str:
    pdf_bytes = _make_pdf_bytes(FIVE_PAGE_NOTES)
    resp = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("control_5_pages.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 202
    return resp.json()["document"]["id"]


def test_step8_9_10_11_full_phase3_flow() -> None:
    app = _build_phase3_app()
    client = TestClient(app)
    alice = {"Authorization": "Bearer token-alice"}
    bob = {"Authorization": "Bearer token-bob"}

    doc_id = _upload_5_page_pdf(client, alice)

    # --- Step 9: TextRank highlights across 5 pages ---
    hl_resp = client.get(f"/api/documents/{doc_id}/highlights", headers=alice)
    assert hl_resp.status_code == 200
    hl_data = hl_resp.json()
    assert hl_data["method"] == "textrank"
    assert hl_data["page_count"] == 5
    for page in hl_data["pages"]:
        assert page["highlighted_count"] >= 1
        assert page["total_sentences"] >= 4
        # Ensure filler/exam-tip sentence is NOT the #1 key sentence on page 1
        if page["page_number"] == 1:
            rank_one = next(s for s in page["sentences"] if s["rank"] == 1)
            assert "margin note" not in rank_one["text"].lower()
    # Bob cannot read Alice's highlights
    assert client.get(f"/api/documents/{doc_id}/highlights", headers=bob).status_code == 404

    # --- Step 8: Generate 5 MCQs, verify privacy, report a question & submit ---
    gen_resp = client.post(
        "/api/quizzes/generate",
        headers=alice,
        json={"document_id": doc_id, "num_questions": 5},
    )
    assert gen_resp.status_code == 201
    quiz = gen_resp.json()
    quiz_id = quiz["id"]
    assert len(quiz["questions"]) == 5
    # Answers hidden before submission
    assert all(q["correct_index"] is None for q in quiz["questions"])
    # Bob cannot view Alice's private quiz
    assert client.get(f"/api/quizzes/{quiz_id}", headers=bob).status_code == 404

    # Report one question
    q0_id = quiz["questions"][0]["id"]
    report_resp = client.post(
        f"/api/quizzes/{quiz_id}/questions/{q0_id}/report",
        headers=alice,
        json={"reason": "Wrong source page", "details": "Check page 1"},
    )
    assert report_resp.status_code == 201
    assert report_resp.json()["status"] == "open"

    # Submit: miss Q1 (Routh Hurwitz) & Q2 (Bode Plot), get Q3/Q4/Q5 right -> score 3/5
    submit_resp = client.post(
        f"/api/quizzes/{quiz_id}/submit",
        headers=alice,
        json={"answers": [0, 2, 2, 1, 2]},
    )
    assert submit_resp.status_code == 200
    attempt = submit_resp.json()
    assert attempt["score"] == 3
    assert attempt["total_questions"] == 5
    assert attempt["percentage"] == 60.0
    assert all(r["explanation"] and r["source_page"] >= 1 for r in attempt["results"])

    # --- Step 10: Missed topics return sooner than mastered ones ---
    revise_resp = client.get("/api/revision/today", headers=alice)
    assert revise_resp.status_code == 200
    revise_data = revise_resp.json()
    due_topics = {item["topic"] for item in revise_data["due_items"]}
    upcoming_topics = {item["topic"] for item in revise_data["upcoming_items"]}
    assert {"Routh Hurwitz", "Bode Plot"} <= due_topics
    assert {"Nyquist Criterion", "Root Locus", "PID Controller"} <= upcoming_topics

    # Missed interval must strictly be shorter than good/mastered interval
    missed_item = next(i for i in revise_data["due_items"] if i["topic"] == "Routh Hurwitz")
    good_item = next(i for i in revise_data["upcoming_items"] if i["topic"] == "PID Controller")
    assert missed_item["interval_days"] < good_item["interval_days"]
    assert missed_item["next_review_at"] < good_item["next_review_at"]

    # Manual review rating "easy" advances topic interval further
    review_resp = client.post(
        "/api/revision/review",
        headers=alice,
        json={"topic": "PID Controller", "rating": "easy", "document_id": doc_id},
    )
    assert review_resp.status_code == 200
    assert review_resp.json()["interval_days"] > good_item["interval_days"]
    assert review_resp.json()["status_label"] == "mastered"

    # --- Step 11a: Weak-topic dashboard & score over time ---
    dash_resp = client.get("/api/dashboard/summary", headers=alice)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_documents"] == 1
    assert dash["total_quizzes"] == 1
    assert dash["total_attempts"] == 1
    assert dash["average_score_pct"] == 60.0
    assert dash["streak_days"] >= 1
    assert dash["reported_questions_count"] == 1
    assert dash["total_questions_generated"] == 5
    assert dash["reported_rate_pct"] == 20.0
    weak_names = {t["topic"] for t in dash["weak_topics"]}
    assert {"Routh Hurwitz", "Bode Plot"} == weak_names
    assert len(dash["score_over_time"]) == 5

    # --- Step 11b: Email reminders with opt-out ---
    preview_on = client.get("/api/reminders/preview", headers=alice).json()
    assert preview_on["will_send"] is True
    assert "Routh Hurwitz" in preview_on["body"]

    opt_out = client.put(
        "/api/preferences/reminders",
        headers=alice,
        json={"email_reminders_enabled": False, "reminder_frequency": "daily", "preferred_hour_utc": 13},
    )
    assert opt_out.status_code == 200
    assert opt_out.json()["email_reminders_enabled"] is False
    assert opt_out.json()["reminder_frequency"] == "off"

    preview_off = client.get("/api/reminders/preview", headers=alice).json()
    assert preview_off["will_send"] is False

    # --- Step 11c: Shared quiz link works WITHOUT login ---
    share_resp = client.post(f"/api/quizzes/{quiz_id}/share", headers=alice)
    assert share_resp.status_code == 200
    share_token = share_resp.json()["share_token"]
    assert share_resp.json()["share_path"] == f"/shared-quiz/{share_token}"

    # Friend opens shared quiz with NO Authorization header
    public_quiz = client.get(f"/api/shared-quizzes/{share_token}")
    assert public_quiz.status_code == 200
    assert len(public_quiz.json()["questions"]) == 5
    assert all(q["correct_index"] is None for q in public_quiz.json()["questions"])

    # Friend submits perfect answers
    friend_submit = client.post(
        f"/api/shared-quizzes/{share_token}/submit",
        json={"answers": [1, 0, 2, 1, 2], "taker_name": "Rohan"},
    )
    assert friend_submit.status_code == 200
    assert friend_submit.json()["score"] == 5
    assert friend_submit.json()["percentage"] == 100.0

    # Shared submission must NOT alter Alice's private attempt count or average score
    dash_after = client.get("/api/dashboard/summary", headers=alice).json()
    assert dash_after["total_attempts"] == 1
    assert dash_after["average_score_pct"] == 60.0
