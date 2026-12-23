# Plan: Google/GitHub login, GitHub repo picker, new sign-in page, security pass

Date: 2026-12-23 · Branch: `auth-security` (from `agents-rebuild`)

## 1. What Dhayanithi asked
1. "Continue with Google" and "Continue with GitHub".
2. With GitHub: list the user's public repos and pick one to check.
3. Put every credential in named variables (values come later) and say where they live.
4. A sign-in/sign-up page that looks like Check&Ship, not a generic app.
5. Check that login and sign-up are correct, and check the security of the whole app.
6. No password or other important secret visible in the browser's network tab or saved in the browser.

## 2. Research (what the current rules are)
- **GitHub OAuth apps support PKCE since 14 Jul 2025** (S256 only) — [GitHub changelog](https://github.blog/changelog/2025-07-14-pkce-support-for-oauth-and-github-app-authentication/), [docs](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps).
- **Google**: authorization code flow with `state` + PKCE, scope `openid email profile`; identify users by `sub`, not email; trust email only when `email_verified` is true — [Google OpenID Connect reference](https://developers.google.com/identity/openid-connect/reference).
- **GitHub emails** need scope `user:email`; a token without `repo` scope only sees public repos, which is all we scan.
- **OAuth basics we follow**: server-side code exchange (client secret never reaches the browser), `state` checked against an HttpOnly cookie (stops login-CSRF), PKCE, exact redirect URIs, no tokens in URLs, provider tokens never sent to the browser.

## 3. Security audit findings (independent read-only review, verified against the code)
| # | Severity | Finding | Fix in this plan |
|---|---|---|---|
| 1 | High | User AI key saved in `localStorage`, sent in every scan request, not cleared on logout | Store the key on the server, encrypted (AES-GCM); browser only sees "saved, ends in …a1b2" |
| 2 | High | Code masking (before AI/traces/reports) misses PEM key bodies, `password = "..."`, `whsec_`, AWS secret keys | Extend `mask()` |
| 3 | High | Rate limit uses the left-most `X-Forwarded-For` (client can fake it) | Use the right-most entry (the one our host's proxy adds) |
| 4 | Medium | Deleting an account leaves scans, traces and uploads | Delete all of them |
| 5 | Medium | Lockout per email lets anyone lock a victim out; memory maps never shrink | Count per (IP, email), prune old entries |
| 6 | Medium | Sign-up says "account already exists" (email enumeration) | Needs email verification (no mail service yet) — **kept, noted as open** |
| 7 | Medium | `/api/ai/models` has no rate limit (key-testing oracle) | Rate limit it |
| 8 | Medium | Old uploads only cleaned when the same user uploads again | Sweep all users' old uploads |
| 9 | Medium | Agent `search` tool compiles any regex (ReDoS) | Safe search: literal unless the pattern is simple, plus a size cap |
| 10 | Low | Expired sessions never deleted; no "log out everywhere" | Clean expired sessions; add "log out of all devices" |
| 11 | Low | Wrong JSON types (number instead of string) cause 500s | Type checks |
| 13 | Low | GitHub `ref` not restricted | Allow only `[\w./-]`, no `..` |
| 14 | Low | `/api/health` shows APP_ENV | Remove it |
| 15 | Low | Report HTML may print AI text unescaped | Escape |
| — | Open | Two-user test runs in the request thread; email verification/CAPTCHA; breached-password check | Noted for later |

## 4. "Nothing secret in the network tab" — what is and isn't possible
- **Login/sign-up password**: the browser turns the password into a proof first (PBKDF2-SHA256, 100 000 rounds, salted with the email, WebCrypto). The network tab shows `password_proof: 64 hex chars`, never the password. The server hashes the proof again (600 000 rounds) before storing. Honest limit: the proof is still the login credential for Check&Ship, so HTTPS is still required; it protects the real password (which people reuse elsewhere) from DevTools, HAR files and logging proxies.
- **AI key**: typed once in Settings and sent once to be saved (encrypted at rest). After that no request or response contains it. Scans use the saved key on the server.
- **Supabase test-user passwords (two-user test)**: Supabase needs the real password, so they must be sent once in that request. They are used in memory only and never stored, logged or returned. The page clears them after the run.
- **Session**: HttpOnly cookie; JavaScript can't read it; never in a response body or URL.
- **OAuth**: the provider's code is in the callback URL (standard, one-time, useless without our client secret + PKCE verifier). Provider tokens never reach the browser.
- **Browser storage**: nothing secret in localStorage/sessionStorage. The old `csh_ai_settings` entry is deleted on load.

## 5. Credentials (Dhayanithi fills these later) — in `app/backend/.env`
| Variable | Where to get it |
|---|---|
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Cloud Console > APIs & Services > Credentials > OAuth client ID (Web application) |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | GitHub > Settings > Developer settings > OAuth Apps > New OAuth App |
| `OAUTH_REDIRECT_BASE` | The public address the browser uses for `/api` (dev: `http://localhost:5173`) |
| `SECRET_KEY` | Already exists; now also encrypts saved AI keys and GitHub tokens — keep it stable |

Callback URLs to register: `<OAUTH_REDIRECT_BASE>/api/auth/oauth/google/callback` and `<OAUTH_REDIRECT_BASE>/api/auth/oauth/github/callback`.
Buttons only appear when both values of a provider are set.

## 6. Steps (each ends with tests + a commit)
1. **Backend security fixes**: `secretbox.py` (AES-GCM), auth hardening (password proof, lockout, delete-everything, session cleanup, log-out-all), rate limits, XFF, uploads sweep, masking, safe search, ref check, report escaping, type checks.
2. **OAuth + GitHub repos + saved AI key** (backend): `oauth.py`, new routes, account linking rules, `/api/github/repos`, `/api/ai/key`.
3. **Frontend**: new sign-in page (the "access check" design), OAuth buttons, password proof, repo picker on New check, Settings (saved key, connected accounts, log out everywhere), remove localStorage key.
4. **Docs + final checks**: `.env.example`, README, DECISIONS, GLOSSARY; all tests; build; push.

## 7. Account rules for OAuth
- Find the user by provider id (Google `sub`, GitHub user id).
- Else, if the provider says the email is verified and an account has that email, link the provider to it.
- Else create a new account (only from the sign-up page, where the terms box is ticked).
- "Connect GitHub" while logged in links GitHub to the current account (refused if that GitHub account belongs to someone else).
- Accounts made before the password-proof change: they log in once with Google/GitHub (same email) or are asked to set a new password through that route. (Only dev accounts exist today.)
