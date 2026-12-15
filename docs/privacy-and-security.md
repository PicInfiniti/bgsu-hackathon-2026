# Privacy and security

[Back to README](../README.md)

Falcon Follow-up holds notes about students: feedback, homework, and sometimes health or insurance remarks. This page
says what protects that data, what is tested, and what is **not** covered. To report a problem, see
[SECURITY.md](../SECURITY.md).

## Who can see what

| Data | Coach | Player | Not signed in |
|---|---|---|---|
| Roster, meetings, notes, schedule, film, boards | All | — | — |
| Their own homework, calendar, private notes | All | Own only; health and insurance records hidden | — |
| Film and boards | All | Only what the coach shared with them | Film-pack link: the films in that pack, until it expires (14 days) or is revoked |
| Chats | Chats they are a member of | Chats they are a member of | — |

This is enforced **on the server**, not by hiding buttons:
- `ApiAccessMiddleware` keeps players to `/api/auth/*`, `/api/me*`, `/api/chat/*`, `GET /api/ai/status` and shared film.
- Each view checks the role again, and chat views check membership.
- `test_security_suite.py` reads every route from the URL list and checks visitors, players and the coach against each.
  A new route is covered automatically.

## AI and privacy

| Control | Default | Tested by |
|---|---|---|
| **Private mode**: no AI call at all | On | `test_private_mode_makes_zero_aivana_calls_on_every_ai_endpoint` (all 8 AI routes) |
| **Name codes**: player names, nicknames and jersey numbers replaced before sending | Always, when Private mode is off | `test_payloads_sent_to_aivana_carry_codes_not_player_names` |
| **Health and insurance sentences kept local** before extraction | On | `test_privacy_controls.py` |
| Health and insurance records never sent to Ask or the preparation brief | Always | `test_ask_never_reads_records_with_a_sensitive_topic_even_without_the_flag` |
| Chat is never sent to Aivana | Always | `test_messages_are_encrypted_at_rest_and_never_reach_aivana` |
| Token budget stops calls at 100% | When the coach sets a budget | `test_budget_at_100_percent_stops_calls_before_anything_is_sent...` |
| Hard AI limits from the server's environment (`AI_HARD_LIMIT_TOKENS`, `AI_DAILY_LIMIT_TOKENS`): calls stop before anything is sent, Settings cannot lift them, and the check fails closed | When the server sets them | `test_ai_hard_limits.py` |
| Online demo visitors work on private copies: one visitor's changes are never shown to another | Always in demo mode | `test_each_visitor_gets_a_private_copy_and_the_shared_data_is_untouched` |
| The online demo makes no AI calls unless the server allows it with both limits set | Always in demo mode | `test_demo_makes_no_ai_calls_unless_explicitly_allowed_with_limits` |
| Unapproved drafts deleted after N days | Off | `test_privacy_controls.py` |
| Speaker grouping runs on the coach's device: the local recording and voice comparisons never leave the page and are thrown away; saved lines keep no voice data; consent is asked for every recording | Off (opt-in) | `speaker-grouping.spec.js` (no request leaves the site; saved lines carry only name, times, text, source), `test_speaker_tags.py` |

**Limits of these controls**
- The health filter is a word list (injury, medical, trainer, insurance, rehab, concussion, and similar). A sentence that
  describes a health matter without those words is sent. The coach is told how many sentences were held back.
- Name codes cover roster names, nicknames and jersey numbers. Other identifying details written in a note (a hometown,
  a family member's name) are sent as written.
- Aivana's own retention of requests is governed by Aivana's terms, not by this app.
- **Voice dictation is not covered by Private mode.** It uses the browser's own speech recognition: Chrome sends the
  audio to Google and Edge to Microsoft to turn it into text. The Voice tab says so. Typing keeps everything local.

## Accounts

- Passwords hashed with **Argon2**. Sign-in is blocked for 15 minutes after 5 failures (django-axes).
- Sessions are HttpOnly cookies; every change needs a CSRF token.
- Players join only with a single-use invite code from the coach. Wrong codes are limited to 10 per 15 minutes per address.
- One team per installation.

## Data at rest

- With `DATA_ENCRYPTION_KEY` set, names, emails, notes, meeting records, drafts, chat and board contents are encrypted
  with Fernet (AES-128-CBC with HMAC-SHA256). The list of fields is in [database.md](database.md).
  `test_text_written_through_the_app_never_appears_in_the_database_file` scans every table for a marker.
- **Not encrypted:** event titles, film titles and clip labels, jersey numbers and positions, and the email look-up hash
  (an unkeyed SHA-256, so someone holding the database can test whether a guessed email has an account).
- Uploaded film and photos are stored as files outside the web root and served only through checked views. They are
  **not** encrypted on disk.
- The key lives in `backend/.env` or the environment. Never in the browser, the repository, or logs.

## The page

- Content Security Policy: scripts only from the app itself, no inline scripts, `frame-ancestors 'none'`. Embedded video
  only from YouTube (no-cookie) and Vimeo.
- Every value from the server is escaped before it is put in the page. Checked by hand on 2026-12-13 with HTML payloads
  in events, notes, chat, group names and film: none rendered as HTML, and there were 0 policy violations.
- Security headers: `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options: DENY`; with `COOKIE_SECURE=1`
  (hosting over HTTPS): secure cookies, redirect to HTTPS and HSTS.

## Secrets and dependencies

- `.env` files are ignored by git; only `backend/.env.example` with empty values is committed.
- Tests remove the Aivana and encryption keys from their environment, so a test run can't use a real key.
- CI runs `pip-audit`, `npm audit` and a gitleaks secret scan on every push. On 2026-12-13 both audits reported 0 known
  vulnerabilities.
- Before the public deployment on 2026-12-15: `pip-audit` (app requirements, and the onnx/onnxruntime used only to
  build the speaker models) and `npm audit` reported 0 known vulnerabilities; `manage.py check --deploy` with the
  demo settings warned only about HSTS subdomains/preload, which are left off on purpose (the site lives on a shared
  onrender.com address); a pattern scan of the whole public-demo history found only test placeholders, no keys.
- Licences of what the online demo serves: onnxruntime-web MIT, Silero VAD MIT, CAM++ apache-2.0 on its model card
  (trained on VoxCeleb, which is CC BY 4.0 "for research purposes"; see
  [diarization-evaluation.md](diarization-evaluation.md)). Python packages are permissive; psycopg (LGPL) is only used
  with PostgreSQL.
- Code audit results: [AUDIT.md](AUDIT.md).

## Not covered

- No independent security review or penetration test has been done.
- No audit log of who viewed which record.
- No per-coach permissions: every coach on an install sees everything.
- Backups are the operator's job; there is no built-in backup.
- The app is not a medical or insurance record system and isn't designed for FERPA or HIPAA compliance.

## Made-up data only

Every player, note and record in this repository is made up. Don't commit real student data. The online demo uses its own
made-up team and accounts with random passwords, with Private mode forced on and no AI key.
