# FastAPI → Django parity checklist

Option 1 (step by step), chosen by Salma on Nov 25, 2026. Every area was first served through a temporary bridge, then
rewritten as Django models and Django views one at a time. **The bridge is gone (Nov 27): every route is a Django view on
Django models, and the Django version runs without FastAPI installed.** The plain-Python logic modules in `backend/`
(validation, extraction, Aivana client and privacy, dates, grade maths, ICA) are still imported: they contain no web
framework and no storage the Django version uses.

Legend: **Native** = Django models/views.

| Area | FastAPI | Django | How it's served | Tested in Django |
|---|---|---|---|---|
| Sign-in, sign-out, sessions, CSRF | ✅ | ✅ | Native (Argon2, django-axes, httpOnly + SameSite cookies) | ✅ test_accounts |
| demo/demo (DEMO_LOGIN=1) | ✅ | ✅ | Native | ✅ |
| Roles from the account, role mismatch | ✅ | ✅ | Native | ✅ |
| Invites (single use, 14 days), linking players | ✅ | ✅ | Native | ✅ |
| Access rules (players only reach their own pages) | ✅ | ✅ | Native middleware + per-view permissions | ✅ test_bridge |
| Security headers, no CORS, no API docs | ✅ | ✅ | Native | ✅ |
| Encrypted emails/names (same key, same format) | ✅ | ✅ | Native `EncryptedTextField` | ✅ |
| Admin page (coaches only) | — | ✅ | Native | ✅ |
| Player pages: homework, calendar, own notes, shared film/boards | ✅ | ✅ | Native views; reads meetings/events via the reused code | ✅ |
| Sharing film / boards (coach) | ✅ | ✅ | Native `Share` model | ✅ |
| Meetings, extraction drafts, coach approval, review log, homework | ✅ | ✅ | **Native** `meetings` models (encrypted documents) + DRF views | ✅ test_meetings_notes + import |
| Notes, folders, versions, pen strokes, photo/ink files, settings, bell | ✅ | ✅ | **Native** `notes` models (encrypted) + DRF views | ✅ test_meetings_notes + import |
| Note media: photo/pen files, photo-to-text, transcript clean-up | ✅ | ✅ | **Native** views (files in `NOTE_FILES_DIR`) | ✅ test_ai + test_meetings_notes |
| Schedule: events, repeats, .ics export, search, checklist, who played | ✅ | ✅ | **Native** `schedule` models + DRF views | ✅ test_schedule + import |
| Roster / players (add, edit, inactive, next season) | ✅ | ✅ | **Native** `roster.Player` model + DRF views; encrypted names/photo | ✅ test_roster + import |
| Player development / status | ✅ | ✅ | **Native** views | ✅ test_schedule |
| Film room: films, uploads + range streaming, clips, cut-ups, notes (encrypted), grades, summaries, drawings, skill checks, film packs | ✅ | ✅ | **Native** `film` models + DRF views | ✅ test_film + import |
| Strategy boards (revisions, conflict check, sharing) | ✅ | ✅ | **Native** `boards` model (encrypted) + DRF views | ✅ test_boards + import |
| Ask Aivana, recommendations, note recap, player Ask, preparation brief (streamed) | ✅ | ✅ | **Native** `ai` views (the Ask brain reads the Django models) | ✅ test_ai + **39/39 through Django** |
| Aivana privacy: names → codes before every call, Private mode ON by default (setting in the Django DB) | ✅ | ✅ | **Native** (same Aivana client) | ✅ test_ai (no call when private; no real name in payloads) |
| AI usage: tokens per call and feature (Aivana's own numbers), monthly budget, 80% warning (coach-only Settings card) | — | ✅ | **Native** `ai.AiUsage` (numbers only) | ✅ test_ai_usage + ai-usage.test.js |
| ICA voice separation (2+ microphones, coach labels the tracks) | ✅ | ✅ | **Native** view (same ICA code, on this computer only) | ✅ test_ica |
| Chat (members only, encrypted, block/report/delete) | ✅ | ✅ | Native models + DRF views + Channels socket | ✅ test_chat + 2-window browser check |
| Voice/video calls (ring, accept/decline, missed, join, max 6) | ✅ (calls-wip) | ✅ | Native Channels signaling | ✅ test_chat + browser: decline, then accept, video both ways |
| Importing the FastAPI database | — | ✅ | `manage.py import_fastapi_db` (reads a copy; passwords keep working, become Argon2) | ✅ test_import + real run on Salma's data (copy) |
| Native Django models for meetings, notes, film, strategy, roster | — | — | Phase D2+, one area at a time | — |

| Native Django models for every area | — | ✅ | 10 Django apps, real migrations, data moved from the old tables | ✅ 52 Django tests |

Database: SQLite now; PostgreSQL-ready (`DATABASE_URL`, `requirements-postgres.txt`, id counters reset after import).
No PostgreSQL server was available on this computer, so it was not run on PostgreSQL yet.
