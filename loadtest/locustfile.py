"""Locust load test for AI Study Coach (Phase 4, Step 15).

Run with FAKE_AI_MODE=true on a staging/local backend (NEVER against prod paid AI):
    locust -f loadtest/locustfile.py --host http://localhost:8000 --headless -u 100 -r 10 -t 1m
    locust -f loadtest/locustfile.py --host http://localhost:8000 --headless -u 500 -r 25 -t 2m
    locust -f loadtest/locustfile.py --host http://localhost:8000 --headless -u 1000 -r 50 -t 3m

Pass criteria (from PRD):
- Error rate < 1%
- Normal endpoints (p95) < 2,000 ms
"""

from __future__ import annotations

import os
from locust import HttpUser, between, task


class StudyCoachUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        self.token = os.getenv("LOADTEST_BEARER_TOKEN", "").strip()
        self.headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @task(5)
    def health_check(self) -> None:
        self.client.get("/health", name="GET /health")

    @task(3)
    def root_endpoint(self) -> None:
        self.client.get("/", name="GET /")

    @task(2)
    def list_documents(self) -> None:
        if not self.token:
            return
        self.client.get("/api/documents", headers=self.headers, name="GET /api/documents")

    @task(1)
    def dashboard_summary(self) -> None:
        if not self.token:
            return
        self.client.get("/api/dashboard/summary", headers=self.headers, name="GET /api/dashboard/summary")

    @task(1)
    def revise_today(self) -> None:
        if not self.token:
            return
        self.client.get("/api/revision/today", headers=self.headers, name="GET /api/revision/today")
