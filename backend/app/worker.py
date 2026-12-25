"""Standalone Redis ingestion worker process.

Run from `backend/`:
    python -m app.worker
"""

from __future__ import annotations

import logging
import time

from app.config import get_settings
from app.services.embeddings import build_embedder
from app.services.ingestion import process_ingestion_job
from app.services.queue import RedisJobQueue
from app.services.store import build_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("study_coach.worker")


def run_worker() -> None:
    settings = get_settings()
    store = build_store(settings)
    embedder = build_embedder(settings)
    queue = RedisJobQueue(settings.redis_url, settings.redis_queue_name)

    logger.info("Worker listening on Redis queue '%s'...", settings.redis_queue_name)

    while True:
        try:
            payload = queue.dequeue(timeout_seconds=5)
            if not payload:
                continue

            logger.info("Processing ingestion job %s", payload.get("job_id"))
            process_ingestion_job(payload, store=store, embedder=embedder, settings=settings)
        except KeyboardInterrupt:
            logger.info("Worker stopping.")
            break
        except Exception as exc:
            logger.exception("Job failed: %s", exc)
            # Re-queue up to max_job_retries for transient failures
            if "payload" in locals() and payload:
                retry_count = int(payload.get("retry_count", 0)) + 1
                if retry_count <= settings.max_job_retries:
                    payload["retry_count"] = retry_count
                    time.sleep(min(2 * retry_count, 10))
                    queue.enqueue(payload)
            else:
                time.sleep(2)


if __name__ == "__main__":
    run_worker()
