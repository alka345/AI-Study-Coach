# Phase 6: Launch Month Playbook (Goal: 1,000 Sign-Ups)

Built from your uploaded PRD and Vibe Coding Build Plan. Remember: **use only notes and question papers you are allowed to share.**

## Weekly Milestones

| Launch Week | Action | Target Total Sign-Ups | Built-In Tooling |
|---|---|---:|---|
| **Week 1** | Invite classmates, juniors, and your 30 beta testers | **100** | Public waitlist form (`/?ref=CLASSMATES`) + `/feedback` |
| **Week 2** | Share free GATE EE quizzes in Telegram & WhatsApp groups | **300** | **Copy Invite Message** button on `/quiz` + public `/shared-quiz/:token` |
| **Week 3** | Recruit campus ambassadors at other colleges | **600** | Personalized referral URLs (`/?ref=COLLEGE_CODE`) tracked in `GET /api/launch/metrics` |
| **Week 4** | Run a weekly mock test with a live leaderboard | **1,000** | Public leaderboard right on `/shared-quiz/:token` |

## PRD Success Metrics Scorecard
Check live progress via `GET /api/launch/metrics` (authenticated):
- **Total sign-ups:** goal `1,000`
- **First quiz completion rate:** goal `50%` of sign-ups
- **7-day retention:** goal `25%` return after 7 days
- **Reported wrong questions:** goal `< 5%`
- **Learning impact:** compare delayed-test scores against a control group studying normally

## Copy-Paste Templates

### WhatsApp / Telegram Quiz Invite (Week 2)
> Preparing for **GATE EE Control Systems**?
> Take this free 5-question MCQ quiz (with explanations + source pages) and see where you rank on the leaderboard — no sign-up needed:
> `https://YOUR-APP.vercel.app/shared-quiz/YOUR_TOKEN`

### Campus Ambassador Pitch (Week 3)
> Hey! I built **AI Study Coach** — a free web app for GATE EE students to upload their own PDF notes, ask doubts with page citations, highlight key points, and take daily spaced-repetition quizzes.
> Could you share this link with your EE study group?
> `https://YOUR-APP.vercel.app/?ref=YOUR_COLLEGE_CODE`
> Every sign-up from your college is tracked automatically!

### Weekly Mock Test Announcement (Week 4)
> **Sunday GATE EE Mock Test — Control Systems**
> 1. Open the mock quiz link: `https://YOUR-APP.vercel.app/shared-quiz/YOUR_TOKEN`
> 2. Enter your name (no account required)
> 3. Beat the top score on the live leaderboard before 9 PM IST!

## Pre-Launch Quick Checklist
- [ ] Run [schema.sql](../supabase/schema.sql) so `waitlist_signups` is created in Supabase
- [ ] Deploy frontend (Vercel) + backend (Render/Railway/Fly.io) with `APP_ENV=production` and `FAKE_AI_MODE=false`
- [ ] Add your Vercel URL to Google Cloud Console **Authorized JavaScript origins** and `FRONTEND_ORIGINS` on the backend
- [ ] Run backup + `--dry-run` restore check once
