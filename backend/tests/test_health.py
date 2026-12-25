"""Stage 1/2 verification tests for health, root, and CORS."""

from fastapi.testclient import TestClient

from app.main import create_app


client = TestClient(create_app())


def test_root_returns_hello_message() -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Hello from AI Study Coach API!"
    assert payload["stage"] == 6
    assert payload["docs_url"] == "/docs"


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["stage"] == 6
    assert payload["auth_provider"] == "google"
    assert payload["llm_provider"] == "groq"
    assert "timestamp" in payload


def test_cors_allows_configured_frontend_origin() -> None:
    response = client.get(
        "/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
