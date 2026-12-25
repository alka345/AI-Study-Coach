"""Phase 4 verification tests covering Steps 12, 13, 14, 15, and 16."""

from __future__ import annotations

import json
import os
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.config import get_settings
from app.main import create_app
from app.services.store import InMemoryDataStore
from app.services.usage import fake_llm_caller
from scripts.backup_data import _compute_checksum
from scripts.restore_data import _verify_snapshot
from tests.test_phase2 import CONTROL_SYSTEMS_10_TOPICS, KeywordTestEmbedder, _make_pdf_bytes


def _build_phase4_app():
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
    app.state.llm_caller = fake_llm_caller
    return app, store


def test_security_headers_and_no_secret_leak() -> None:
    app, _ = _build_phase4_app()
    client = TestClient(app)

    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("x-request-id")
    body = resp.text.lower()
    assert "groq_api_key" not in body
    assert "service_role" not in body
    assert "sb_secret_" not in body
    assert "gsk_" not in body
    assert resp.json()["error_tracking"] in {"logging", "sentry"}


def test_daily_ai_limit_and_monthly_cap_return_429() -> None:
    app, _ = _build_phase4_app()
    base = get_settings()
    limited = base.__class__(
        **{
            **base.__dict__,
            "daily_ai_limit_per_user": 2,
            "monthly_ai_call_cap": 100,
            "monthly_ai_budget_usd": 50.0,
        }
    )
    app.dependency_overrides[get_settings] = lambda: limited
    client = TestClient(app)
    alice = {"Authorization": "Bearer token-alice"}
    bob = {"Authorization": "Bearer token-bob"}

    # Upload 1 doc for Alice
    pdf_bytes = _make_pdf_bytes([t[0] for t in CONTROL_SYSTEMS_10_TOPICS[:2]])
    upload = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 202

    # First 2 AI calls succeed
    for _ in range(2):
        r = client.post("/api/qa/ask", headers=alice, json={"question": "Routh Hurwitz stability"})
        assert r.status_code == 200

    usage = client.get("/api/usage/me", headers=alice).json()
    assert usage["used_today"] == 2
    assert usage["remaining_today"] == 0

    # 3rd AI call for Alice returns 429 with Retry-After
    blocked = client.post("/api/qa/ask", headers=alice, json={"question": "Bode plot magnitude"})
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers

    # Bob is NOT blocked by Alice's daily limit
    bob_ok = client.post("/api/qa/ask", headers=bob, json={"question": "Routh Hurwitz stability"})
    assert bob_ok.status_code == 200

    # Global monthly cap blocks everyone
    capped = base.__class__(**{**limited.__dict__, "daily_ai_limit_per_user": 10, "monthly_ai_call_cap": 3})
    app.dependency_overrides[get_settings] = lambda: capped
    cap_blocked = client.post("/api/qa/ask", headers=bob, json={"question": "Routh Hurwitz stability"})
    assert cap_blocked.status_code == 429


def test_dpdp_consent_export_feedback_and_account_deletion() -> None:
    app, _ = _build_phase4_app()
    client = TestClient(app)
    alice = {"Authorization": "Bearer token-alice"}
    bob = {"Authorization": "Bearer token-bob"}

    # Under 18 or missing privacy acceptance rejected
    assert (
        client.post(
            "/api/privacy/consent",
            headers=alice,
            json={"confirmed_age_18_plus": False, "accepted_privacy_policy": True},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/privacy/consent",
            headers=alice,
            json={"confirmed_age_18_plus": True, "accepted_privacy_policy": False},
        ).status_code
        == 400
    )

    ok_consent = client.post(
        "/api/privacy/consent",
        headers=alice,
        json={"confirmed_age_18_plus": True, "accepted_privacy_policy": True, "policy_version": "1.0"},
    )
    assert ok_consent.status_code == 200
    assert ok_consent.json()["policy_version"] == "1.0"

    # Both users upload a doc
    pdf_bytes = _make_pdf_bytes([t[0] for t in CONTROL_SYSTEMS_10_TOPICS[:2]])
    client.post("/api/documents/upload", headers=alice, files={"file": ("alice.pdf", pdf_bytes, "application/pdf")})
    client.post("/api/documents/upload", headers=bob, files={"file": ("bob.pdf", pdf_bytes, "application/pdf")})

    # Beta feedback is private to submitter
    fb = client.post(
        "/api/feedback",
        headers=alice,
        json={"category": "bug", "message": "Button alignment slightly tight on mobile", "page_path": "/quiz"},
    )
    assert fb.status_code == 201
    assert len(client.get("/api/feedback", headers=alice).json()) == 1
    assert client.get("/api/feedback", headers=bob).json() == []

    # Data export returns only Alice's data
    exported = client.get("/api/privacy/export", headers=alice).json()
    assert len(exported["documents"]) == 1
    assert exported["documents"][0]["filename"] == "alice.pdf"
    assert len(exported["feedback"]) == 1
    assert exported["consent"]["confirmed_age_18_plus"] is True

    # Wrong confirm text rejected
    bad_del = client.request("DELETE", "/api/privacy/account", headers=alice, json={"confirm_text": "no"})
    assert bad_del.status_code == 400

    # Correct confirm text deletes ALL of Alice's data without touching Bob
    del_ok = client.request("DELETE", "/api/privacy/account", headers=alice, json={"confirm_text": "DELETE"})
    assert del_ok.status_code == 200
    assert del_ok.json()["deleted"] is True
    assert del_ok.json()["deleted_documents"] == 1

    assert client.get("/api/documents", headers=alice).json() == []
    assert client.get("/api/feedback", headers=alice).json() == []
    assert client.get("/api/privacy/consent", headers=alice).json() is None
    assert len(client.get("/api/documents", headers=bob).json()) == 1


def test_fake_ai_mode_disabled_in_production_and_backup_checksum() -> None:
    with patch.dict(os.environ, {"APP_ENV": "production", "FAKE_AI_MODE": "true"}, clear=False):
        prod_settings = get_settings()
        assert prod_settings.fake_ai_mode is False

    # Fake quiz output parses as valid 5-MCQ JSON
    fake_quiz = json.loads(fake_llm_caller([{"role": "system", "content": "Return JSON with options"}], get_settings()))
    assert len(fake_quiz["questions"]) == 5

    # Backup checksum verification passes valid snapshot & rejects tampering
    tables = {"documents": [{"id": "d1", "filename": "a.pdf"}]}
    snapshot = {"sha256": _compute_checksum(tables), "tables": tables}
    assert _verify_snapshot(snapshot)["documents"][0]["id"] == "d1"

    tampered = {"sha256": snapshot["sha256"], "tables": {"documents": [{"id": "d1", "filename": "evil.pdf"}]}}
    try:
        _verify_snapshot(tampered)
        assert False, "Expected checksum mismatch error"
    except ValueError as exc:
        assert "Checksum mismatch" in str(exc)
