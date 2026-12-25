# Load Testing & Backup Verification (Phase 4, Steps 13 & 15)

## 1. Load Test at 100 → 500 → 1,000 Users (Fake AI Replies)
Never run heavy load tests directly against paid/rate-limited Groq endpoints.

1. Start the backend in **staging/local** mode with `FAKE_AI_MODE=true` *(automatically disabled if `APP_ENV=production`)*:
   ```powershell
   $env:FAKE_AI_MODE="true"
   cd backend
   .\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
   ```
2. Install Locust in a separate tool environment if needed (`pip install locust`).
3. Run the stepped load tests:
   ```powershell
   locust -f loadtest/locustfile.py --host http://localhost:8000 --headless -u 100 -r 10 -t 1m
   locust -f loadtest/locustfile.py --host http://localhost:8000 --headless -u 500 -r 25 -t 2m
   locust -f loadtest/locustfile.py --host http://localhost:8000 --headless -u 1000 -r 50 -t 3m
   ```
4. **Pass mark:** `< 1%` errors and p95 latency `< 2,000 ms`.

## 2. Check Groq Rate Limits Separately (1 Tiny Request)
```powershell
backend\.venv\Scripts\python.exe loadtest\check_ai_rate_limit.py
```

## 3. Database Backup & Restore Drill
```powershell
cd backend
.\.venv\Scripts\python.exe scripts\backup_data.py
.\.venv\Scripts\python.exe scripts\restore_data.py ..\backups\backup_YYYYMMDD_HHMMSS.json --dry-run
```
Remove `--dry-run` only when intentionally restoring a verified snapshot.
