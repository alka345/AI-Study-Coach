"""Phase 6 verification tests covering Leaderboard, Waitlist & Launch Metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.main import create_app
from app.services.store import InMemoryDataStore
from tests.test_phase3 import _fake_quiz_llm, _upload_5_page_pdf
from tests.test_phase2 import KeywordTestEmbedder


def _build_phase6_app():
    app = create_app()
    store = InMemoryDataStore()
    embedder = KeywordTestEmbedder()
    users = {
        "token-alice": AuthenticatedUser(id="google-alice-1", email="alice@gmail.com", name="Alice"),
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


def test_phase6_leaderboard_waitlist_and_metrics() -> None:
    app = _build_phase6_app()
    client = TestClient(app)
    alice = {"Authorization": "Bearer token-alice"}

    doc_id = _upload_5_page_pdf(client, alice)
    quiz = client.post(
        "/api/quizzes/generate",
        headers=alice,
        json={"document_id": doc_id, "num_questions": 5},
    ).json()
    quiz_id = quiz["id"]
    share_token = client.post(f"/api/quizzes/{quiz_id}/share", headers=alice).json()["share_token"]

    # Three friends submit scores publicly (NO auth header)
    client.post(f"/api/shared-quizzes/{share_token}/submit", json={"answers": [0, 0, 0, 0, 0], "taker_name": "Kiran"})
    client.post(f"/api/shared-quizzes/{share_token}/submit", json={"answers": [1, 0, 2, 1, 2], "taker_name": "Rohan"})
    client.post(f"/api/shared-quizzes/{share_token}/submit", json={"answers": [1, 0, 2, 0, 0], "taker_name": "Meera"})

    # Leaderboard sorts highest score first & leaks NO private emails or user IDs
    lb = client.get(f"/api/shared-quizzes/{share_token}/leaderboard")
    assert lb.status_code == 200
    body = lb.json()
    assert body["total_submissions"] == 3
    assert [e["taker_name"] for e in body["entries"]] == ["Rohan", "Meera", "Kiran"]
    assert [e["rank"] for e in body["entries"]] == [1, 2, 3]
    assert body["entries"][0]["score"] == 5
    assert "alice@gmail.com" not in lb.text
    assert "google-alice-1" not in lb.text

    # Waitlist rejects under-18 and invalid email
    assert (
        client.post("/api/waitlist", json={"email": "kid@example.com", "confirmed_age_18_plus": False}).status_code
        == 400
    )
    assert (
        client.post("/api/waitlist", json={"email": "not-an-email", "confirmed_age_18_plus": True}).status_code
        == 400
    )

    # Valid waitlist sign-ups with campus ambassador referral codes + duplicate check
    w1 = client.post(
        "/api/waitlist",
        json={"email": "s1@college.edu", "name": "Dev", "college": "IIT", "referral_code": "iitkgp", "confirmed_age_18_plus": True},
    )
    assert w1.status_code == 201
    assert w1.json()["already_registered"] is False

    w1_dup = client.post(
        "/api/waitlist",
        json={"email": "S1@COLLEGE.EDU", "confirmed_age_18_plus": True},
    )
    assert w1_dup.status_code == 201
    assert w1_dup.json()["already_registered"] is True

    client.post(
        "/api/waitlist",
        json={"email": "s2@college.edu", "referral_code": "IITKGP", "confirmed_age_18_plus": True},
    )

    # Launch metrics requires auth and returns live PRD targets + referral counts
    assert client.get("/api/launch/metrics").status_code == 401
    metrics = client.get("/api/launch/metrics", headers=alice).json()
    assert metrics["target_signups"] == 1000
    assert metrics["waitlist_count"] == 2
    assert metrics["total_quizzes_created"] == 1
    assert metrics["total_shared_submissions"] == 3
    assert metrics["referral_counts"] == {"IITKGP": 2}
