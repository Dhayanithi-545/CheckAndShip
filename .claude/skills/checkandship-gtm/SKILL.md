---
name: checkandship-gtm
description: Go-to-market playbook for Check&Ship with zero network and zero budget - the 14-day demand test, collecting buyer evidence, proof-first outreach using our own demo app, where vibe-coding founders hang out (r/vibecoding, r/lovable, r/Supabase, Lovable Discord, X, LinkedIn, Product Hunt), message templates, platform rules, pricing tests, payments from India, tracking, and kill criteria. Use this skill whenever the user asks about finding clients, outreach, posts, cold email, LinkedIn, Reddit, X, Discord, the landing page, pricing, payments, the demand test, first customer, or "how do I get users", and whenever drafting any message to a founder.
---

# Check&Ship go-to-market

Zero network, zero budget. Strategy: **show, then offer.** Our proof is a video of our own broken demo app being fixed. Every message names the founder's app and offers an opt-in check. Claude drafts; the founder sends personally. Never automate sending.

## The 14-day demand test (before building the full agent)
1. **Evidence log** (`tracking/evidence-log.csv`, see Tracking): 30 minutes a day reading r/vibecoding, r/lovable, r/Supabase, r/SaaS, X. Search phrases like "is my app secure", "RLS", "got hacked", "before launch", "need someone to review". Save at least 20 real posts with link, date, quote.
2. **Demo proof:** our own Supabase app, broken on purpose → 3-minute video: user A reads user B's data → fix → re-test passes.
3. **One-page site:** the video, what they get, "5 founding slots at $49", an opt-in form. Host on Cloudflare Pages or Render (Vercel Hobby forbids commercial use).
4. **Outreach:** 10 proof-first messages a day from day 8.
5. **Gate (day 14):** at least 10 opt-in requests and 2 paid pre-orders. If not, stop and rethink the offer or audience with the founder. Do not keep building on hope.

## Where buyers are
- r/vibecoding (~370k; ~60% of new posts held by AutoModerator; new accounts filtered; direct pitches removed; use weekly showcase threads).
- r/lovable, r/Supabase, r/SideProject (most permissive for founder posts), r/SaaS and r/startups (promotion only in designated threads).
- Lovable Discord (160k+), "built with" showcases, Product Hunt launches, X "just launched" posts, LinkedIn founders mentioning Lovable/Bolt/Replit/Cursor.
- Best buyers: real users or revenue, about to launch, raising, or signing a business customer. Skip hobby apps.

## Platform rules
- Warm up accounts: answer questions helpfully with no links for the first week.
- Read each subreddit's rules before posting. Disclose that you built the service. Value first, link only where allowed.
- LinkedIn free: ~100 connection requests a week. Connect without a note, message after acceptance.
- Never mass-DM. Never post about anyone's real app.

## Message rules
- Under 80 words. Name their app. One specific, true point. Link the demo video. Offer a free opt-in check (staging only, with permission). One call to action. No pricing in the first message.
- Never say or imply their app is leaking. Never fear-sell.
- Follow up once after 3 days with something new, once after 7 days, then stop.

## Templates
**DM / email:** "Hi [Name], saw you launched [App] with [Lovable]. Congrats. I check AI-built apps for one common problem before launch: users seeing each other's data when database rules are off. 3-min demo on my own test app: [link]. Happy to run a free check on your staging copy if useful. No pressure either way. [Name]"

**Reddit/X value post:** "I built a Lovable + Supabase app with a common mistake on purpose, then fixed it. Here is the 3-minute walkthrough and a 5-point checklist you can run yourself." Offer free checks in comments only where rules allow.

## Cold email (later)
Needs your own domain (~$10–15, ask the founder first), SPF/DKIM/DMARC, warm-up at 5–10 a day. Until then lead with Reddit, X, LinkedIn. Include who you are and an opt-out line. No bought lists.

## Pricing tests
Free opt-in (first 5–10) → $49 founding (5 slots) → $149 check → $399 check + fix → $79/month Ship Safely. Trust tricks: credit the $149 toward the fix; "free if we find fewer than N real issues". Record every price reaction in the tracker.

## Payments from India (start day 1, KYC takes days)
Stripe India is invite-only. PayPal works for individuals (~4.4% + fixed fee). Also set up a bank-transfer option (Wise, Payoneer or Skydo). Export of services is zero-rated for GST; registration generally not needed under ₹20 lakh turnover. Verify current rules before the first invoice.

## Tracking
Copy the empty templates from `assets/` into `tracking/` (git-ignored, because it holds real names) and fill those copies: `tracking/outreach-tracker.csv` after every action, `tracking/evidence-log.csv` daily. Never fill the templates in `assets/`. Weekly review: messages, replies, opt-ins, paid.

## Kill criteria
Day 14: ≥10 opt-ins and ≥2 paid pre-orders. Day 30: ≥3% reply rate after 150 targeted messages. After 10 free checks: ≥1 paid sale. If missed, tell the founder plainly and propose the fallback (security questionnaire answer pack) or a changed audience.
