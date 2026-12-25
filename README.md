# AI Study Coach — Stage-Wise Build

A web app for **GATE EE aspirants (18+)** starting with **Control Systems**: upload your PDF notes, search by topic, ask questions with exact page citations (RAG via Groq), highlight key points with TextRank, take auto-generated MCQ quizzes, and revise weak topics daily.

## Tech Stack
- **Auth:** Direct **Google Authentication** (`@react-oauth/google` + `google-auth` ID token verification in FastAPI)
- **Frontend:** React (Vite) + React Router — hosted on **Vercel**
- **Backend:** FastAPI (Python) + `pypdf` + `redis` — hosted on **Render / Railway / Fly.io**
- **Database, Storage & Vectors:** Supabase Postgres + `pgvector` + private Storage bucket *(backend-only via `SUPABASE_SERVICE_ROLE_KEY`; NOT used for auth)*
- **Job Queue:** Redis list queue + standalone Python worker (`python -m app.worker`)
- **LLM API:** Groq API (`GROQ_API_KEY` kept in `.env` / host settings, never in code)
- **Embeddings:** Local `sentence-transformers` (`all-MiniLM-L6-v2`, 384 dims) — free, works alongside Groq

## Phase 2 Setup (Core App & RAG)

### 1. Google Authentication (Google Cloud Console)
1. Go to **Google Cloud Console → APIs & Services → Credentials**.
2. Click **Create Credentials → OAuth client ID** → **Web application**.
3. Under **Authorized JavaScript origins**, add:
   - `http://localhost:5173`
   - your Vercel URL (once deployed)
4. Copy the **Client ID** (looks like `...apps.googleusercontent.com`).
   - Put it in `backend/.env` as `GOOGLE_CLIENT_ID=...`
   - Put it in `frontend/.env` as `VITE_GOOGLE_CLIENT_ID=...`

### 2. Supabase (Database, `pgvector` & Private Storage Only)
1. Open your Supabase project → **SQL Editor → + New query**.
2. Paste and run [supabase/schema.sql](supabase/schema.sql).
   - Stores `user_id` as `text` (your verified Google user ID `sub`)
   - Locks down direct public/anon table access with RLS so only FastAPI (`SUPABASE_SERVICE_ROLE_KEY`) can access rows
   - Creates the `match_document_chunks` `pgvector` RPC and private `notes` storage bucket
3. Copy your **Project URL** and **service_role key** from **Project Settings → API** into `backend/.env`.

### 3. Backend (FastAPI + Redis Worker)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Optional for real local embeddings (free):
pip install -r requirements-embeddings.txt
Copy-Item .env.example .env
```
Fill in `backend/.env` (`GOOGLE_CLIENT_ID`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, and `JOB_QUEUE_MODE=inline` if not running Redis locally yet).

Start the API:
```powershell
uvicorn app.main:app --reload --port 8000
```
Start the Redis worker *(only when `JOB_QUEUE_MODE=redis`)*:
```powershell
python -m app.worker
```
Run automated tests:
```powershell
pytest -c pytest.ini -v
```

### 4. Frontend (React + Vite)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
```
Fill in `frontend/.env` (**never put secret keys here**):
- `VITE_API_URL=http://localhost:8000`
- `VITE_GOOGLE_CLIENT_ID=<your-google-client-id>`

Start the frontend:
```powershell
npm run dev
```

## Security Rule
Never commit `.env`, `SUPABASE_SERVICE_ROLE_KEY`, or `GROQ_API_KEY` to GitHub. Only `.env.example` belongs in Git.

## Phase 3: Learning Features (Steps 8–11)
1. Re-run [supabase/schema.sql](supabase/schema.sql) in **Supabase → SQL Editor** (safe/idempotent — uses `create table if not exists` to add `quizzes`, `quiz_questions`, `quiz_attempts`, `question_reports`, `revision_items`, and `user_preferences`).
2. Restart the FastAPI backend and Vite frontend.
3. New student-facing pages:
   - **`/highlights`** — TextRank key-point sentence highlights on each PDF page
   - **`/quiz`** — Generate 5 MCQs with explanations, source pages, saved scores, **"Report wrong question"** button, and shareable quiz links
   - **`/shared-quiz/:shareToken`** — Public link where friends can take a shared quiz with no account required
   - **`/revise`** — Spaced repetition **Revise Today** queue (missed topics return sooner than mastered ones)
   - **`/progress`** — Weak-topic dashboard (score by topic over time, streak, reported rate) + opt-out email reminder settings and live preview
