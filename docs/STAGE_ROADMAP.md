# AI Study Coach — Stage Roadmap & Requirements

Derived from the uploaded PRD, Vibe Coding Build Plan, and Step-wise Implementation documents.

## Target User & Goals
- **Primary user:** GATE EE aspirants aged 18+, studying from their own notes (first subject: **Control Systems**).
- **Goals (launch month targets):**
  - 1,000 sign-ups in the launch month
  - 50% of sign-ups finish a first quiz
  - 25% return 7 days after sign-up
  - Under 5% of quiz questions reported as wrong
  - Higher delayed-test scores than studying normally

## Stages (Phases)

### Stage 1 / Phase 1: Setup (Weeks 1–3)
| Step | What to do | Done when |
|---|---|---|
| 1 | Install VS Code, Git, Python and Node.js; create GitHub, Supabase, Vercel and Groq accounts | All tools show a version number |
| 2 | Create a React (Vite) page and a FastAPI backend | Both run on your laptop |
| 3 | Deploy both online | A public link works |

### Stage 2 / Phase 2: Core App & RAG (Weeks 4–7)
| Step | What to do | Done when |
|---|---|---|
| 4 | Add Supabase login with security rules (RLS) | A second account can't see your data |
| 5 | Add PDF upload (text PDFs, up to 10 MB) through a Redis job queue | A 20-page PDF shows Ready within 2 minutes |
| 6 | Extract, chunk and embed text into pgvector (using a separate embedding model, since Groq handles LLM chat/quiz only) | Searching a topic returns the right passage |
| 7 | Add question answering with page numbers; say 'not found' if absent | 10 test questions cite the right page |

### Stage 3 / Phase 3: Learning Features (Weeks 8–11)
| Step | What to do | Done when |
|---|---|---|
| 8 | Generate 5 MCQs in fixed format with answers, explanations, source page; save scores; add report button | 30 questions checked by hand |
| 9 | Highlight key sentences with TextRank | Highlights look sensible on 5 pages |
| 10 | Add a Revise today page using spaced repetition rules | Wrong answers return sooner |
| 11 | Add weak-topic dashboard, email reminders (opt-out) and quiz share links | A friend uses a shared quiz |

### Stage 4 / Phase 4: Production Readiness (Weeks 12–14)
| Step | What to do | Done when |
|---|---|---|
| 12 | Protect keys and data; limit uploads; set daily AI limits and monthly spending cap | Checked by an experienced developer |
| 13 | Add retries, error tracking (e.g. Sentry) and database backups | A backup restore works |
| 14 | Add privacy policy, consent and account deletion (DPDP Act); age 18+ only | Visible and working |
| 15 | Load test at 100, 500, then 1,000 users using fake AI replies; check AI rate limit separately | Under 1% errors, pages under 2 seconds |
| 16 | Run a beta with 30 students | No blocking bugs |

### Stage 5 / Phase 5: ML & DL Work (Weeks 15–16)
| Step | What to do | Done when |
|---|---|---|
| 17 | Label sentences and fine-tune BERT (start labelling from week 5) | Beats TextRank on F1 on held-out text |
| 18 | Train forgetting prediction (logistic or half-life regression) | Beats rules on held-out data |

### Stage 6 / Phase 6: Launch Month (Goal: 1,000 sign-ups)
- Week 1: Invite classmates, juniors and beta testers (100 sign-ups)
- Week 2: Share free GATE EE quizzes in student groups (300 sign-ups)
- Week 3: Recruit campus ambassadors (600 sign-ups)
- Week 4: Run a weekly mock test with leaderboard (1,000 sign-ups)

## Priority Scope
- **P0 (Must ship at launch):** Sign-up/login, PDF upload, Ask my notes (RAG), Auto quiz, Key-point highlights (TextRank), Revise today
- **P1 (Should ship):** Weak-topic dashboard, Email reminders & quiz sharing
- **P2 (Can follow):** Timed exam mode, BERT key points, Forgetting prediction
- **Not in v1:** Mobile app, scanned/handwritten notes, payments, users under 18
