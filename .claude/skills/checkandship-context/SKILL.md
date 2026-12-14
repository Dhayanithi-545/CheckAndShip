---
name: checkandship-context
description: Core background for Check&Ship, a fixed-price launch safety check for apps built with AI tools (Lovable, Bolt, v0, Replit, Cursor) on Supabase or Firebase - the problem, the evidence, the offer, buyers, pricing to test, competitors, decisions already made, confidence levels and kill criteria. Use this skill whenever working in the Check&Ship repo or whenever the user mentions Check&Ship, vibe-coded apps, vibe coding, Lovable, Supabase RLS, Firebase rules, app security checks, launch readiness, the demand test, pricing or clients, even if they do not say "Check&Ship". Read it before designing, coding, explaining or writing anything about the product.
---

# Check&Ship: project context

## The problem
Non-technical founders build apps with AI tools and connect them to Supabase or Firebase. The app works, so they launch. But database rules (Row Level Security, RLS) are missing or wrong, so any visitor or any logged-in user can read other users' data. Secret keys may sit in the browser code.

Evidence (late 2026):
- Crissy Field / Handelsblatt study (2 Nov 2026): 159,041 Lovable projects; 34,545 on Supabase; 24,664 returned records without login; 7,403 exposed tables with emails. Authors say it is not a confirmed leak rate.
- UpGuard: 16,326 Supabase databases with readable tables, personal data in 55.8% (TechCrunch, Sep 2026).
- Lovable's own docs: its checks cannot guarantee an app is secure; "publish anyway" is still possible.
- Scanners check that a rule **exists**, not that it **blocks** access. "RLS on" is not "RLS right".

## The offer
"Launch Safety Check". Founder gives: read access to code (GitHub export), a **staging** copy of the project, and a signed permission + scope note. Within 48–72 hours they get:
1. Plain-English report (what is wrong, why it matters, how bad).
2. Short screen-recorded video.
3. Fixes as a pull request.
4. Re-test proving the fixes work.

**Do not sell "a scanner"** (a dozen exist, free to ~$49/month). Our value: two-account testing, fixing, re-testing, explaining.

## Pricing to test (hypotheses, not facts)
| Offer | Price |
|---|---|
| Free mini-check (opt-in only) | $0, first 5–10 founders |
| Founding-customer check | $49, first 5 paid slots |
| Launch Safety Check | $149 |
| Check + Fix (PR + re-test) | $399; $149 credited if they upgrade in 30 days |
| Ship Safely plan | $79/month per app (only for apps with paying users) |
Market anchors: small sellers publish $99–$499; Upwork "Lovable" jobs median fixed budget ~$500; agency rescues $4K–$15K+.

## Buyers
Not every exposed app: only ~2.3% of owners fixed holes a month after being told. Buyers have something to lose: real users or revenue, about to launch publicly, raising money, or signing a business customer.
Where: r/vibecoding (~370k, strict spam filter), r/lovable, r/Supabase, Lovable Discord (160k+), "just launched" posts on X and Product Hunt, LinkedIn founders who mention these tools.

## Competitors and the gap
Built-in: Lovable Security view (redesigned 8 Dec 2026, checks at publish, auto-fix), Supabase Security Advisor. Supabase stopped auto-exposing new tables (enforced for existing projects from 30 Oct 2026). Many scanner micro-SaaS. Agencies and Upwork freelancers.
Gap: done-for-you fix + two-user test + re-verify + plain English, especially for apps **outside** Lovable (Bolt, v0, Replit, Cursor) and for problems scanners miss: wrong-but-present rules, auth logic, secrets in the bundle, AI endpoints with no spending cap, payment webhook flaws, no backups.
**The narrow "RLS missing" pitch may have only 6–12 months.** Widen checks over time.

## Decisions already made (2026-12-14)
- Chosen over 20 other ideas researched (scored 33/45, next best 27). AgentTrial paused.
- Name: Check&Ship. Folder/repo: CheckAndShip.
- Python. Free LLM APIs (Groq, Gemini; others later). No local models.
- Sell first: 14-day demand test before building the full agent.
- Later path: widen into "production readiness" (tests, structure) and agent testing for the builder's career.

## Confidence (be honest about this always)
- Problem is real: ~90%. Founders pay $99–500: ~70%. First paying client in 60–90 days: ~30–40%.
- Missing evidence: no first-hand buyer quotes collected yet; no solo seller with verified revenue in this niche; no data on free-to-paid conversion.

## Kill criteria
- Day 14: at least 10 opt-in requests and 2 paid pre-orders, or change the offer/audience.
- Day 30: at least 3% reply rate after 150 targeted messages.
- After 10 free checks: at least 1 paid sale.

## Related skills
`checkandship-phase-mentor` (how we work), `safe-security-testing` (legal and safety lines), `vibe-app-audit` (audit method), `audit-report-writer` (reports), `checkandship-gtm` (selling).
Research: `docs/research/idea-research-report.md`, notes in `docs/research/notes/`.
