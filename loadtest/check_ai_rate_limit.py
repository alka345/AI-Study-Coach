"""Separate low-volume Groq rate-limit checker (Phase 4, Step 15).

Inspects Groq's `x-ratelimit-*` headers using 1 tiny request so you never
accidentally burn quota or pay for thousands of calls during load tests.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    if not settings.groq_api_key:
        print("GROQ_API_KEY is missing in backend/.env")
        sys.exit(1)

    url = f"{settings.groq_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": settings.groq_model,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 16,
        "temperature": 0.0,
    }

    resp = httpx.post(url, headers=headers, json=body, timeout=20)
    print(f"Model: {settings.groq_model}")
    print(f"HTTP status: {resp.status_code}")
    for key, value in sorted(resp.headers.items()):
        if "ratelimit" in key.lower() or "retry-after" in key.lower():
            print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
