-- ============================================================================
-- AI Study Coach — Database Schema (Supabase Postgres + pgvector + Storage)
-- Uses direct Google Authentication (NOT Supabase Auth).
-- `user_id` stores the verified Google user ID ("sub" claim from ID token).
-- Run this in Supabase Dashboard -> SQL Editor (once).
-- ============================================================================

-- 1. Enable pgvector extension for semantic embeddings
create extension if not exists vector;
create extension if not exists pgcrypto;

-- 2. Documents table (one row per uploaded PDF, owned strictly by Google sub)
create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    filename text not null,
    storage_path text not null,
    file_size_bytes integer not null check (file_size_bytes > 0 and file_size_bytes <= 10485760),
    page_count integer not null default 0,
    chunk_count integer not null default 0,
    status text not null default 'queued'
        check (status in ('queued', 'processing', 'ready', 'failed')),
    error_message text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_documents_user_id on public.documents (user_id);

-- 3. Ingestion jobs table (tracks Redis queue processing state)
create table if not exists public.ingestion_jobs (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents (id) on delete cascade,
    user_id text not null,
    status text not null default 'queued'
        check (status in ('queued', 'processing', 'ready', 'failed')),
    attempts integer not null default 0,
    error_message text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_ingestion_jobs_user_id on public.ingestion_jobs (user_id);
create index if not exists idx_ingestion_jobs_document_id on public.ingestion_jobs (document_id);

-- 4. Document chunks table with pgvector embedding (384 dims for all-MiniLM-L6-v2)
create table if not exists public.document_chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents (id) on delete cascade,
    user_id text not null,
    page_number integer not null check (page_number >= 1),
    chunk_index integer not null check (chunk_index >= 0),
    content text not null,
    embedding vector(384) not null,
    created_at timestamptz not null default now()
);

create index if not exists idx_document_chunks_user_id on public.document_chunks (user_id);
create index if not exists idx_document_chunks_document_id on public.document_chunks (document_id);
create index if not exists idx_document_chunks_embedding_hnsw
    on public.document_chunks using hnsw (embedding vector_cosine_ops);

-- 5. Q&A history table (keeps user questions and grounded citations private)
create table if not exists public.qa_messages (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    document_id uuid references public.documents (id) on delete set null,
    question text not null,
    answer text not null,
    found boolean not null default false,
    citations jsonb not null default '[]'::jsonb,
    model text,
    created_at timestamptz not null default now()
);

create index if not exists idx_qa_messages_user_id on public.qa_messages (user_id);

-- 6. Auto-update updated_at timestamp
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists trg_documents_updated_at on public.documents;
create trigger trg_documents_updated_at
    before update on public.documents
    for each row execute function public.set_updated_at();

drop trigger if exists trg_ingestion_jobs_updated_at on public.ingestion_jobs;
create trigger trg_ingestion_jobs_updated_at
    before update on public.ingestion_jobs
    for each row execute function public.set_updated_at();

-- ============================================================================
-- 7. Lock down direct public/anon table access with RLS.
--    Because Google Auth tokens are verified by FastAPI, only the backend
--    (using SUPABASE_SERVICE_ROLE_KEY) reads/writes tables and strictly scopes
--    every query to the verified Google `sub` user_id.
-- ============================================================================

alter table public.documents enable row level security;
alter table public.ingestion_jobs enable row level security;
alter table public.document_chunks enable row level security;
alter table public.qa_messages enable row level security;

revoke all on table public.documents from anon, authenticated;
revoke all on table public.ingestion_jobs from anon, authenticated;
revoke all on table public.document_chunks from anon, authenticated;
revoke all on table public.qa_messages from anon, authenticated;

grant all privileges on table public.documents to service_role;
grant all privileges on table public.ingestion_jobs to service_role;
grant all privileges on table public.document_chunks to service_role;
grant all privileges on table public.qa_messages to service_role;

-- ============================================================================
-- 8. pgvector similarity search RPC (strictly scoped by Google user_id)
-- ============================================================================

drop function if exists public.match_document_chunks(vector, uuid, uuid, int, float);

create or replace function public.match_document_chunks(
    query_embedding vector(384),
    p_user_id text,
    p_document_id uuid default null,
    match_count int default 5,
    match_threshold float default 0.2
)
returns table (
    id uuid,
    document_id uuid,
    filename text,
    page_number integer,
    chunk_index integer,
    content text,
    similarity float
)
language sql
stable
as $$
    select
        c.id,
        c.document_id,
        d.filename,
        c.page_number,
        c.chunk_index,
        c.content,
        1 - (c.embedding <=> query_embedding) as similarity
    from public.document_chunks c
    join public.documents d on d.id = c.document_id
    where c.user_id = p_user_id
      and d.user_id = p_user_id
      and (p_document_id is null or c.document_id = p_document_id)
      and (1 - (c.embedding <=> query_embedding)) >= match_threshold
    order by c.embedding <=> query_embedding
    limit match_count;
$$;

revoke execute on function public.match_document_chunks(vector, text, uuid, int, float) from public, anon, authenticated;
grant execute on function public.match_document_chunks(vector, text, uuid, int, float) to service_role;

-- ============================================================================
-- 9. Private Storage Bucket ("notes") — accessed only via FastAPI backend
--    Object path format: {google_sub}/{document_id}.pdf
-- ============================================================================

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('notes', 'notes', false, 10485760, array['application/pdf'])
on conflict (id) do nothing;

-- ============================================================================
-- PHASE 3: Learning Features (Auto Quiz, Reports, Revise Today, Dashboard,
--          Reminders & Quiz Sharing)
-- ============================================================================

-- 10. Quizzes table
create table if not exists public.quizzes (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    document_id uuid references public.documents (id) on delete set null,
    title text not null,
    topic text not null,
    share_token text unique,
    created_at timestamptz not null default now()
);

create index if not exists idx_quizzes_user_id on public.quizzes (user_id);
create index if not exists idx_quizzes_share_token on public.quizzes (share_token);

-- 11. Quiz questions table (5 MCQs per quiz with explanation & source page)
create table if not exists public.quiz_questions (
    id uuid primary key default gen_random_uuid(),
    quiz_id uuid not null references public.quizzes (id) on delete cascade,
    user_id text not null,
    question_index integer not null check (question_index >= 0),
    question_text text not null,
    options jsonb not null,
    correct_index integer not null check (correct_index >= 0 and correct_index <= 3),
    explanation text not null,
    topic text not null,
    source_page integer not null check (source_page >= 1),
    source_filename text not null default ''
);

create index if not exists idx_quiz_questions_quiz_id on public.quiz_questions (quiz_id);
create index if not exists idx_quiz_questions_user_id on public.quiz_questions (user_id);

-- 12. Quiz attempts / saved scores
create table if not exists public.quiz_attempts (
    id uuid primary key default gen_random_uuid(),
    quiz_id uuid not null references public.quizzes (id) on delete cascade,
    user_id text,
    taker_name text,
    is_shared_submission boolean not null default false,
    answers jsonb not null,
    score integer not null check (score >= 0),
    total_questions integer not null check (total_questions > 0),
    topic_scores jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_quiz_attempts_user_id on public.quiz_attempts (user_id);
create index if not exists idx_quiz_attempts_quiz_id on public.quiz_attempts (quiz_id);

-- 13. Reported wrong quiz questions
create table if not exists public.question_reports (
    id uuid primary key default gen_random_uuid(),
    question_id uuid not null references public.quiz_questions (id) on delete cascade,
    quiz_id uuid not null references public.quizzes (id) on delete cascade,
    user_id text not null,
    reason text not null,
    details text,
    status text not null default 'open' check (status in ('open', 'reviewed', 'resolved')),
    created_at timestamptz not null default now()
);

create index if not exists idx_question_reports_user_id on public.question_reports (user_id);

-- 14. Spaced repetition / Revise today items (one row per user + topic)
create table if not exists public.revision_items (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    document_id uuid references public.documents (id) on delete set null,
    topic text not null,
    repetitions integer not null default 0,
    interval_days double precision not null default 1.0,
    ease_factor double precision not null default 2.5,
    last_result text not null default 'missed' check (last_result in ('missed', 'hard', 'good', 'easy')),
    times_correct integer not null default 0,
    times_wrong integer not null default 0,
    last_reviewed_at timestamptz not null default now(),
    next_review_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, topic)
);

create index if not exists idx_revision_items_user_due on public.revision_items (user_id, next_review_at);

drop trigger if exists trg_revision_items_updated_at on public.revision_items;
create trigger trg_revision_items_updated_at
    before update on public.revision_items
    for each row execute function public.set_updated_at();

-- 15. User reminder preferences (email reminders with opt-out)
create table if not exists public.user_preferences (
    user_id text primary key,
    email text,
    email_reminders_enabled boolean not null default true,
    reminder_frequency text not null default 'daily'
        check (reminder_frequency in ('daily', 'every_2_days', 'weekly', 'off')),
    preferred_hour_utc integer not null default 13 check (preferred_hour_utc >= 0 and preferred_hour_utc <= 23),
    updated_at timestamptz not null default now()
);

drop trigger if exists trg_user_preferences_updated_at on public.user_preferences;
create trigger trg_user_preferences_updated_at
    before update on public.user_preferences
    for each row execute function public.set_updated_at();

-- Lock down direct public/anon access on Phase 3 tables (accessed via FastAPI backend only)
alter table public.quizzes enable row level security;
alter table public.quiz_questions enable row level security;
alter table public.quiz_attempts enable row level security;
alter table public.question_reports enable row level security;
alter table public.revision_items enable row level security;
alter table public.user_preferences enable row level security;

revoke all on table public.quizzes from anon, authenticated;
revoke all on table public.quiz_questions from anon, authenticated;
revoke all on table public.quiz_attempts from anon, authenticated;
revoke all on table public.question_reports from anon, authenticated;
revoke all on table public.revision_items from anon, authenticated;
revoke all on table public.user_preferences from anon, authenticated;

grant all privileges on table public.quizzes to service_role;
grant all privileges on table public.quiz_questions to service_role;
grant all privileges on table public.quiz_attempts to service_role;
grant all privileges on table public.question_reports to service_role;
grant all privileges on table public.revision_items to service_role;
grant all privileges on table public.user_preferences to service_role;

-- ============================================================================
-- PHASE 4: Production Readiness (AI Usage Caps, DPDP Consent & Beta Feedback)
-- ============================================================================

-- 16. AI usage logs (enforces per-user daily AI limit & global monthly cap)
create table if not exists public.ai_usage_logs (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    feature text not null check (feature in ('ask_notes', 'generate_quiz')),
    provider text not null default 'groq',
    estimated_cost_usd double precision not null default 0.002,
    created_at timestamptz not null default now()
);

create index if not exists idx_ai_usage_logs_user_created on public.ai_usage_logs (user_id, created_at desc);
create index if not exists idx_ai_usage_logs_created on public.ai_usage_logs (created_at desc);

-- 17. DPDP Act user consent records (18+ confirmation & privacy policy version)
create table if not exists public.user_consents (
    user_id text primary key,
    email text,
    confirmed_age_18_plus boolean not null check (confirmed_age_18_plus = true),
    accepted_privacy_policy boolean not null check (accepted_privacy_policy = true),
    policy_version text not null default '1.0',
    accepted_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

drop trigger if exists trg_user_consents_updated_at on public.user_consents;
create trigger trg_user_consents_updated_at
    before update on public.user_consents
    for each row execute function public.set_updated_at();

-- 18. Beta feedback / bug reports (for the 30-student beta)
create table if not exists public.beta_feedback (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    email text,
    category text not null check (category in ('bug', 'wrong_answer', 'feature', 'other')),
    message text not null,
    page_path text,
    status text not null default 'open' check (status in ('open', 'triaged', 'resolved')),
    created_at timestamptz not null default now()
);

create index if not exists idx_beta_feedback_user_id on public.beta_feedback (user_id);

alter table public.ai_usage_logs enable row level security;
alter table public.user_consents enable row level security;
alter table public.beta_feedback enable row level security;

revoke all on table public.ai_usage_logs from anon, authenticated;
revoke all on table public.user_consents from anon, authenticated;
revoke all on table public.beta_feedback from anon, authenticated;

grant all privileges on table public.ai_usage_logs to service_role;
grant all privileges on table public.user_consents to service_role;
grant all privileges on table public.beta_feedback to service_role;

-- ============================================================================
-- PHASE 6: Launch Month (Waitlist / Referral Sign-Ups & Mock Test Leaderboard)
-- ============================================================================

-- 19. Waitlist & campus ambassador referral sign-ups
create table if not exists public.waitlist_signups (
    id uuid primary key default gen_random_uuid(),
    email text not null unique,
    name text,
    college text,
    referral_code text,
    confirmed_age_18_plus boolean not null check (confirmed_age_18_plus = true),
    created_at timestamptz not null default now()
);

create index if not exists idx_waitlist_referral on public.waitlist_signups (referral_code);

alter table public.waitlist_signups enable row level security;
revoke all on table public.waitlist_signups from anon, authenticated;
grant all privileges on table public.waitlist_signups to service_role;

