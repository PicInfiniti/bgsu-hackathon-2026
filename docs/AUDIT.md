# Code audit — Django version (branch `public-demo`)

Date: 2026-12-13. Scope: `backend_django/`, the helper modules it reuses from `backend/`, and `frontend/src`.
Every "fixed" line below has a test or a browser check; nothing is listed as fixed without one.

## Tools and results

| Tool | What it checks | Result |
|---|---|---|
| pip-audit | Known vulnerabilities in `backend_django/requirements.txt` and `backend/requirements.txt` | 0 known vulnerabilities |
| npm audit | Known vulnerabilities in the frontend packages | 0 vulnerabilities |
| bandit | Python security patterns | 35 notes, none exploitable (see below) |
| ruff (F, E9, B rules) | Errors, unused code, likely bugs | 32 notes: unused imports fixed in Django code and the shared helper modules; the rest are style or false positives |
| ESLint (correctness rules) | Undefined names, unreachable code, duplicate keys | 0 errors, 11 unused-variable warnings (5 fixed) |
| vulture | Unused Python code | 6 unused functions found and removed |
| Unused-export check (script) | Frontend exports nothing imports | 5 removed; 3 kept because tests use them |
| Browser probe on the demo build | Stored HTML injection in 6 kinds of text, page security policy | No injected HTML rendered on any of 9 coach and 9 player pages; 0 policy violations |

## Findings

Severity: **High** = could expose or change data it shouldn't; **Medium** = a weakness that needs other conditions; **Low** = hardening or tidiness.

| # | Severity | Finding | Where | Status |
|---|---|---|---|---|
| 1 | Medium | No Content-Security-Policy on the app page, so any future HTML-injection bug could run script | `backend_django/falcon/urls.py` | **Fixed** (c694093): only the app's own scripts, no plugins, no framing. Test `test_app_page_sends_a_strict_security_policy`; browser check found 0 violations |
| 2 | Medium | Invite codes could be guessed without any limit (6 characters, about 1 billion codes) | `backend_django/accounts/views.py` `join_view` | **Fixed** (c694093): 10 wrong codes per address per 15 minutes. Test `test_wrong_invite_codes_are_limited_per_address` |
| 3 | Medium | Ask skipped records flagged sensitive, but not records whose topic is Health or Insurance without the flag. The player portal and preparation already used both rules | `backend/assistant_brain.py` `gather` | **Fixed** (a29b2a5). Test `test_ask_never_reads_records_with_a_sensitive_topic_even_without_the_flag` |
| 4 | Low | Sign-up name had no length check | `join_view` | **Fixed** (c694093): capped at 100 characters |
| 5 | Low | Two inline `onerror` handlers on the login page (blocked by the new policy) | `frontend/src/login-page.js` | **Fixed** (c694093): replaced with event listeners |
| 6 | Low | Unused code left from the step-by-step move off FastAPI: four `take_over` bridges, a roster change listener, a `not_ported` view, unused imports, five unused frontend exports | several | **Removed** (f75359f). All suites pass |
| 7 | Low | The chat WebSocket accepts a connection with no `Origin` header. Browsers always send one, and a sign-in is still required, so this only matters for non-browser clients that already hold a session | `backend_django/chat/consumers.py` | Deferred: documented |
| 8 | Medium | Meeting text written by the coach is sent to Aivana for extraction before anyone knows whether it mentions health or insurance. Names are replaced with codes first, and Private mode blocks the call completely | `backend_django/meetings/views.py` extract | Deferred to the privacy work: a code check that holds back sentences with health or insurance words before sending |
| 9 | Low | Meetings are stored as one encrypted JSON body per meeting, not as rows per record. Encryption at rest is simpler this way, but per-record queries happen in Python | `backend_django/meetings/models.py` | Deferred: listed in `docs/roadmap.md` |
| 10 | Low | One team per installation: the `Team` model exists and accounts, invites and chat are team-scoped, but meetings, roster and film are shared by every coach account on the install | data models | Deferred: documented as a limit; multi-team is on the roadmap |
| 11 | Low | The original FastAPI app (`backend/main.py`) stays in the repository. Django imports only helper modules from `backend/` and never runs the FastAPI app | `backend/` | Kept on purpose (it's the hackathon build, with 176 tests). Explained in `docs/architecture.md` |

## Checked and found OK

- **Access rules.** `ApiAccessMiddleware` sends players away from every `/api/` path except their own (`/api/auth/*`, `/api/me/*`, `/api/chat/*`, `GET /api/ai/status`, and the stream of a film shared with them). Coach views also check `IsCoach`, and player views check `IsLinkedPlayer`.
- **Player data.** Every `/api/me/*` view filters by the signed-in player. Notes are looked up by `id` together with `player_id`. Homework hides records that are sensitive or have a sensitive topic. Films and boards show only what is shared with that player.
- **Chat.** Every message, read, delete, report, rename, add and remove goes through `membership()` (a 403 if you're not a member). People can only be added from your own team. The WebSocket checks sign-in and chat membership.
- **CSRF.** DRF session auth enforces CSRF on every unsafe request, and nothing is `csrf_exempt`. Cookies are `SameSite=Strict`, the session cookie is `HttpOnly`, and both are `Secure` with HSTS when hosted over HTTPS.
- **Settings.** `DEBUG` is off unless `DJANGO_DEBUG=1`. The app refuses to start without `DJANGO_SECRET_KEY`. Hosts are an allow-list. No CORS headers are sent. Sign-in locks for 15 minutes after 5 failures (django-axes).
- **SQL.** The bandit SQL warnings (B608) are column lists built from fixed allow-lists or constant table names. Every value is passed as a parameter.
- **Files.** Film paths are resolved and must stay inside the film folder. Video range requests are checked. Photos must be PNG or JPEG, under 8 MB. ffmpeg runs with a fixed argument list, never through a shell.
- **AI calls.** Every Aivana call goes through `open_request`, which refuses when Private mode is on. Names are pseudonymized before sending. The key stays on the server.
- **Demo password.** The built-in password in `settings.py` only works for the synthetic `*.demo@bgsu.edu` accounts on a local install. The hosted demo creates its own accounts on `demo.example.com` with random passwords.

## Left as is (false positives or style)

- `zip()` without `strict=` (B905), and loop variables in immediately-called lambdas (B023, `import_fastapi_db.py`).
- `try/except/pass` around optional cleanup (`aivana.py`, `assistant_router.py`).
- `urlopen` with the constant `https://api.aivana.ai/v1/` address (B310).
- Unused imports in the FastAPI-only modules of `backend/` (`main.py`, `notebook_routes.py`). They are left untouched so the original build stays as it was.
