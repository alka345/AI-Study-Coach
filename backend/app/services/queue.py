"""Redis job queue for async PDF ingestion (works on Windows & Linux).

Uses simple Redis lists (RPUSH / BLPOP) instead of `rq` because `rq` relies on
`os.fork()`, which is unavailable on Windows.
"""

from __future__ import annotations

import json
from typing import Any

from app.config import Settings


class RedisJobQueue:
    """Pushes and pops JSON ingestion job payloads on a Redis list."""

    def __init__(self, redis_url: str, queue_name: str) -> None:
        import redis

        self.queue_name = queue_name
        self.client = redis.Redis.from_url(redis_url, decode_responses=True)

    def enqueue(self, payload: dict[str, Any]) -> None:
        self.client.rpush(self.queue_name, json.dumps(payload))

    def dequeue(self, timeout_seconds: int = 5) -> dict[str, Any] | None:
        item = self.client.blpop(self.queue_name, timeout=timeout_seconds)
        if not item:
            return None
        _, raw_payload = item
        return json.loads(raw_payload)

    def ping(self) -> bool:
        return bool(self.client.ping())


def build_queue(settings: Settings) -> RedisJobQueue | None:
    if settings.job_queue_mode == "redis":
        return RedisJobQueue(
            redis_url=settings.redis_url,
            queue_name=settings.redis_queue_name,
        )
    if settings.job_queue_mode == "inline":
        return None
    raise ValueError(
        f"Unsupported JOB_QUEUE_MODE '{settings.job_queue_mode}'. Use 'redis' or 'inline'."
    )
