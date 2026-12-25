"""Phase 2 end-to-end verification tests covering Steps 4, 5, 6, and 7.

Uses deterministic unit-test doubles for Supabase auth, Redis queue, local
embeddings, and Groq LLM so every acceptance criterion is verified offline
and reproducibly without paid API calls.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
import time
from typing import Any

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.auth import AuthenticatedUser
from app.main import create_app
from app.services.ingestion import process_ingestion_job
from app.services.rag import NOT_FOUND_MESSAGE, call_groq_chat
from app.services.store import InMemoryDataStore
from app.config import get_settings


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    """Build a valid multi-page text PDF using pypdf (zero external font deps)."""
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)

    for text in page_texts:
        page = writer.add_blank_page(width=612, height=792)
        resources = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
            }
        )
        page[NameObject("/Resources")] = resources

        stream = DecodedStreamObject()
        safe = _escape_pdf_text(text)
        stream.set_data(f"BT /F1 12 Tf 50 720 Td ({safe}) Tj ET".encode("latin-1", "replace"))
        page[NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class KeywordTestEmbedder:
    """Deterministic 384-dim hashed embedder matching all-MiniLM-L6-v2 dimensions."""

    dimension = 384

    def _encode(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        stopwords = {"the", "is", "in", "of", "a", "an", "to", "what", "how", "and", "for", "on", "with"}
        for tok in tokens:
            if tok in stopwords or len(tok) < 2:
                continue
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[bucket] += sign
        norm = math.sqrt(sum(x * x for x in vec))
        return [x / norm for x in vec] if norm > 0 else vec

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode(text)


class FakeQueue:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def enqueue(self, payload: dict[str, Any]) -> None:
        self.items.append(payload)


def _fake_groq_cited_answer(messages: list[dict[str, str]], settings) -> str:
    """Reads the top retrieved excerpt and emits a strictly page-cited response."""
    user_msg = messages[-1]["content"]
    match = re.search(r"\[Excerpt 1 \| File: .*? \| Page (\d+)\]\n(.*?)(?:\n\n|\Z)", user_msg, re.S)
    if not match:
        return NOT_FOUND_MESSAGE
    page_num = match.group(1)
    excerpt = match.group(2).strip()
    return f"According to your notes, {excerpt} [Page {page_num}]"


def _build_test_app(use_fake_queue: bool = False):
    app = create_app()
    store = InMemoryDataStore()
    embedder = KeywordTestEmbedder()
    queue = FakeQueue() if use_fake_queue else None

    users = {
        "token-alice": AuthenticatedUser(id="100000000000000000001", email="alice@gmail.com", name="Alice"),
        "token-bob": AuthenticatedUser(id="100000000000000000002", email="bob@gmail.com", name="Bob"),
    }

    def verify(token: str) -> AuthenticatedUser:
        if token not in users:
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Invalid token")
        return users[token]

    app.state.store = store
    app.state.embedder = embedder
    app.state.queue_override = queue
    app.state.token_verifier = verify
    app.state.llm_caller = _fake_groq_cited_answer
    return app, store, embedder, queue


CONTROL_SYSTEMS_10_TOPICS = [
    ("Routh Hurwitz criterion determines closed loop stability from characteristic polynomial coefficients", "Routh Hurwitz criterion closed loop stability"),
    ("Bode plot displays magnitude in decibels and phase angle versus logarithmic frequency", "Bode plot magnitude decibels phase angle"),
    ("Nyquist stability criterion uses encirclements of the critical point minus one plus j zero", "Nyquist stability criterion encirclements critical point"),
    ("Root locus branches originate at open loop poles and terminate at open loop zeros", "Root locus branches open loop poles zeros"),
    ("Steady state error for a unit step input depends on position error constant Kp", "Steady state error unit step position error constant Kp"),
    ("Gain margin is the reciprocal of open loop magnitude at phase crossover frequency", "Gain margin reciprocal phase crossover frequency"),
    ("Phase margin measures additional phase lag needed at gain crossover frequency to reach instability", "Phase margin gain crossover frequency instability"),
    ("PID controller combines proportional integral and derivative actions to reduce overshoot and error", "PID controller proportional integral derivative"),
    ("Transfer function relates Laplace transform of output to Laplace transform of input under zero initial conditions", "Transfer function Laplace transform zero initial conditions"),
    ("Lead compensator adds positive phase angle and increases system bandwidth and stability margin", "Lead compensator positive phase angle bandwidth"),
]


# --- Step 4: Auth & strict cross-user isolation ---

def test_auth_required_and_second_account_cannot_see_data() -> None:
    app, _, _, _ = _build_test_app(use_fake_queue=False)
    client = TestClient(app)

    # Unauthenticated request rejected
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/me").status_code == 401

    alice = {"Authorization": "Bearer token-alice"}
    bob = {"Authorization": "Bearer token-bob"}

    pdf_bytes = _make_pdf_bytes([t[0] for t in CONTROL_SYSTEMS_10_TOPICS])
    upload = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("control_systems.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]
    job_id = upload.json()["job"]["id"]

    # Alice sees her doc and job
    assert len(client.get("/api/documents", headers=alice).json()) == 1
    assert client.get(f"/api/documents/{doc_id}", headers=alice).status_code == 200
    assert client.get(f"/api/jobs/{job_id}", headers=alice).status_code == 200

    # Bob CANNOT list, fetch, delete, search, or ask over Alice's data
    assert client.get("/api/documents", headers=bob).json() == []
    assert client.get(f"/api/documents/{doc_id}", headers=bob).status_code == 404
    assert client.get(f"/api/jobs/{job_id}", headers=bob).status_code == 404
    assert client.delete(f"/api/documents/{doc_id}", headers=bob).status_code == 404

    bob_search = client.post("/api/search", headers=bob, json={"query": "Routh Hurwitz stability"})
    assert bob_search.status_code == 200
    assert bob_search.json()["results"] == []

    bob_ask = client.post("/api/qa/ask", headers=bob, json={"question": "What is Routh Hurwitz?"})
    assert bob_ask.status_code == 200
    assert bob_ask.json()["found"] is False
    assert bob_ask.json()["answer"] == NOT_FOUND_MESSAGE


# --- Step 5: PDF validation & 20-page upload via queue ---

def test_upload_validation_and_20_page_pdf_ready_under_2_minutes() -> None:
    app, store, embedder, queue = _build_test_app(use_fake_queue=True)
    client = TestClient(app)
    alice = {"Authorization": "Bearer token-alice"}

    # Non-PDF rejected
    bad_ext = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Spoofed extension without PDF magic bytes rejected
    bad_magic = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert bad_magic.status_code == 400

    # Over 10 MB rejected
    too_large = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("huge.pdf", b"%PDF-" + b"0" * (10 * 1024 * 1024 + 1), "application/pdf")},
    )
    assert too_large.status_code == 400

    # Valid 20-page PDF queued to Redis queue and processed by worker
    pages = [f"Control systems lecture page {i}: Nyquist plot and stability analysis for feedback loop {i}." for i in range(1, 21)]
    pdf_20 = _make_pdf_bytes(pages)

    started = time.perf_counter()
    upload = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("control_20_pages.pdf", pdf_20, "application/pdf")},
    )
    assert upload.status_code == 202
    assert upload.json()["queue_mode"] == "redis"
    assert upload.json()["document"]["status"] == "queued"
    assert len(queue.items) == 1

    # Simulate worker popping job and running ingestion pipeline
    process_ingestion_job(queue.items.pop(0), store=store, embedder=embedder, settings=get_settings())
    elapsed = time.perf_counter() - started

    doc_id = upload.json()["document"]["id"]
    doc = client.get(f"/api/documents/{doc_id}", headers=alice).json()
    assert doc["status"] == "ready"
    assert doc["page_count"] == 20
    assert doc["chunk_count"] >= 20
    assert elapsed < 120.0


# --- Step 6 & Step 7: Semantic search + 10 test questions citing right page + not found ---

def test_search_and_10_questions_cite_exact_pages_and_not_found() -> None:
    app, _, _, _ = _build_test_app(use_fake_queue=False)
    client = TestClient(app)
    alice = {"Authorization": "Bearer token-alice"}

    pdf_bytes = _make_pdf_bytes([t[0] for t in CONTROL_SYSTEMS_10_TOPICS])
    upload = client.post(
        "/api/documents/upload",
        headers=alice,
        files={"file": ("control_10_topics.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 202
    doc_id = upload.json()["document"]["id"]

    # Step 6: searching a topic returns the exact matching page passage
    search = client.post(
        "/api/search",
        headers=alice,
        json={"query": "Bode plot magnitude decibels phase", "document_id": doc_id, "top_k": 3},
    )
    assert search.status_code == 200
    top = search.json()["results"][0]
    assert top["page_number"] == 2
    assert "Bode plot" in top["content"]

    # Step 7: all 10 test questions cite the exact right page
    for expected_page, (_, query) in enumerate(CONTROL_SYSTEMS_10_TOPICS, start=1):
        resp = client.post(
            "/api/qa/ask",
            headers=alice,
            json={"question": query, "document_id": doc_id, "top_k": 3},
        )
        assert resp.status_code == 200
        payload = resp.json()
        assert payload["found"] is True, f"Expected found=True for page {expected_page}: {query}"
        assert f"[Page {expected_page}]" in payload["answer"]
        assert payload["citations"][0]["page_number"] == expected_page

    # Absent topic returns explicit 'not found' with zero citations
    absent = client.post(
        "/api/qa/ask",
        headers=alice,
        json={"question": "quantum entanglement teleportation photon", "document_id": doc_id},
    )
    assert absent.status_code == 200
    assert absent.json()["found"] is False
    assert absent.json()["answer"] == NOT_FOUND_MESSAGE
    assert absent.json()["citations"] == []

    # History contains all 11 messages for Alice
    history = client.get("/api/qa/history", headers=alice)
    assert history.status_code == 200
    assert len(history.json()) == 11


# --- Groq retry check ---

def test_call_groq_retries_on_rate_limit_and_succeeds() -> None:
    calls = {"count": 0}

    class FakeResp:
        def __init__(self, status_code: int, body: dict[str, Any]) -> None:
            self.status_code = status_code
            self._body = body

        def json(self) -> dict[str, Any]:
            return self._body

    def fake_post(url, headers, json, timeout):
        calls["count"] += 1
        assert url.endswith("/chat/completions")
        if calls["count"] == 1:
            return FakeResp(429, {"error": "rate limited"})
        return FakeResp(200, {"choices": [{"message": {"content": "Gain margin is 1/|G| [Page 6]"}}]})

    base = get_settings()
    settings = base.__class__(**{**base.__dict__, "groq_api_key": "test-key", "groq_max_retries": 2})
    answer = call_groq_chat([{"role": "user", "content": "hi"}], settings=settings, http_post=fake_post)
    assert calls["count"] == 2
    assert "[Page 6]" in answer
