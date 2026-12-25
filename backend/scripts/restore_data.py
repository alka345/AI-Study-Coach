r"""Verified JSON restore script for Supabase tables (Phase 4, Step 13).

Run from `backend/`:
    .\.venv\Scripts\python.exe scripts\restore_data.py ..\backups\backup_YYYYMMDD_HHMMSS.json --dry-run
    .\.venv\Scripts\python.exe scripts\restore_data.py ..\backups\backup_YYYYMMDD_HHMMSS.json
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.services.store import SupabaseDataStore

# Foreign-key safe insertion order
RESTORE_ORDER = [
    ("documents", "id"),
    ("ingestion_jobs", "id"),
    ("document_chunks", "id"),
    ("qa_messages", "id"),
    ("quizzes", "id"),
    ("quiz_questions", "id"),
    ("quiz_attempts", "id"),
    ("question_reports", "id"),
    ("revision_items", "id"),
    ("user_preferences", "user_id"),
    ("user_consents", "user_id"),
    ("ai_usage_logs", "id"),
    ("beta_feedback", "id"),
]


def _verify_snapshot(snapshot: dict) -> dict[str, list[dict]]:
    tables = snapshot.get("tables")
    expected_hash = snapshot.get("sha256")
    if not isinstance(tables, dict) or not expected_hash:
        raise ValueError("Invalid backup file format.")
    canonical = json.dumps(tables, sort_keys=True, separators=(",", ":")).encode("utf-8")
    actual_hash = hashlib.sha256(canonical).hexdigest()
    if actual_hash != expected_hash:
        raise ValueError(f"Checksum mismatch! expected={expected_hash} actual={actual_hash}")
    return tables


def run_restore(backup_path: Path, dry_run: bool = False) -> None:
    snapshot = json.loads(backup_path.read_text(encoding="utf-8"))
    tables = _verify_snapshot(snapshot)
    print(f"Checksum verified: {snapshot['sha256']}")

    if dry_run:
        print("Dry run mode — verified row counts without writing to database:")
        for table, _ in RESTORE_ORDER:
            print(f"  {table}: {len(tables.get(table, []))} rows")
        return

    store = SupabaseDataStore(get_settings())
    for table, conflict_col in RESTORE_ORDER:
        rows = tables.get(table, [])
        if not rows:
            continue
        batch_size = 50
        for i in range(0, len(rows), batch_size):
            store.client.table(table).upsert(rows[i : i + batch_size], on_conflict=conflict_col).execute()
        print(f"Restored {len(rows)} rows into {table}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/restore_data.py <backup.json> [--dry-run]")
        sys.exit(1)
    path = Path(sys.argv[1])
    is_dry = "--dry-run" in sys.argv[2:]
    run_restore(path, dry_run=is_dry)
