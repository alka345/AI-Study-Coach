r"""Checksummed JSON backup script for all Supabase tables (Phase 4, Step 13).

Run from `backend/`:
    .\.venv\Scripts\python.exe scripts\backup_data.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.services.store import SupabaseDataStore

BACKUP_TABLES = [
    "documents",
    "ingestion_jobs",
    "document_chunks",
    "qa_messages",
    "quizzes",
    "quiz_questions",
    "quiz_attempts",
    "question_reports",
    "revision_items",
    "user_preferences",
    "user_consents",
    "ai_usage_logs",
    "beta_feedback",
]


def _compute_checksum(tables: dict[str, list[dict]]) -> str:
    canonical = json.dumps(tables, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def run_backup(output_dir: Path) -> Path:
    settings = get_settings()
    store = SupabaseDataStore(settings)

    tables: dict[str, list[dict]] = {}
    for table in BACKUP_TABLES:
        res = store.client.table(table).select("*").execute()
        tables[table] = res.data or []

    snapshot = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": "0.4.0",
        "row_counts": {name: len(rows) for name, rows in tables.items()},
        "sha256": _compute_checksum(tables),
        "tables": tables,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_path = output_dir / f"backup_{ts}.json"
    out_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(f"Backup written: {out_path}")
    print(f"SHA-256: {snapshot['sha256']}")
    print(f"Row counts: {snapshot['row_counts']}")
    return out_path


if __name__ == "__main__":
    default_dir = Path(__file__).resolve().parent.parent.parent / "backups"
    target_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else default_dir
    run_backup(target_dir)
