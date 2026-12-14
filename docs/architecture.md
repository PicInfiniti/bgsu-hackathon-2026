# Architecture

[Back to README](../README.md)

## Overview

```
 Browser (vanilla JS, built by Vite)            No API key in the browser, ever.
   coach workspace  |  player app  |  sign-in
          │  JSON over HTTPS, same origin, session cookie + CSRF token
          │  WebSocket /api/chat/ws (chat and call signalling)
          ▼
 Django 5 + DRF, served by Daphne (ASGI) ──────► Aivana API (api.aivana.ai/v1)
   ApiAccessMiddleware: who may reach which /api/ path        only through backend/aivana.py:
   Django apps: accounts, roster, meetings, notes,             Private mode check → token budget check
                schedule, film, boards, chat, features, ai     → names replaced by codes → send
   backend/ helper modules: extraction, dates, grouping,      → answer mapped back to names
                attribution, health filter, security
          │
          ▼
 SQLite (one file)   text fields encrypted with Fernet when DATA_ENCRYPTION_KEY is set
 Files folder        film uploads, note photos (outside the web root, served only through checked views)
```

## Folders

| Folder | What is in it |
|---|---|
| `backend_django/` | The Django project. `falcon/` holds settings, URLs and ASGI. One folder per Django app |
| `backend/` | Plain-Python helper modules shared with the original FastAPI build: Aivana calls, extraction checks, date rules, grouping, pseudonymization, encryption helpers. Django imports them; it never runs `backend/main.py` |
| `frontend/` | Vite project. `src/` is the page code, `test/` unit tests, `e2e/` Playwright tests |
| `data/` | Made-up roster, categories and practice meetings |
| `scripts/` | Benchmark, demo data builder, encryption helper, e2e server, statistics |
| `tests/` | unittest suite for the `backend/` helper modules |

## Django apps

| App | Responsibility |
|---|---|
| `accounts` | Users with a role (coach or player), one team, invites, sign-in, tours, demo mode guard, access middleware |
| `roster` | Players (names encrypted), next-season copy |
| `meetings` | Extraction (`/api/extract`), drafts, approval, edit log, homework completion |
| `notes` | Notebook: notes, folders, versions, pen strokes, photos, settings, notifications |
| `schedule` | Events, weekly repeats, .ics export, "Who played?" lists |
| `film` | Films, uploads with range playback, clips, notes, grades, playlists, diagrams, skill checks, film packs |
| `boards` | Strategy boards with revisions and conflict check |
| `chat` | Direct and group chats, WebSocket consumer, block and report, call signalling |
| `features` | The player's own data (`/api/me/*`) and what the coach shares with players |
| `ai` | Ask Aivana, recap, preparation brief, transcription, voice separation, usage and budget, AI status |

## Request path

1. The browser calls `/api/...` with the session cookie. Every change carries the CSRF token.
2. `ApiAccessMiddleware` (in `accounts`) refuses visitors who aren't signed in, and keeps players to `/api/auth/*`,
   `/api/me*`, `/api/chat/*`, `GET /api/ai/status`, the stream of a film shared with them and film-pack links.
3. The view checks again with a DRF permission (`IsCoach` or `IsLinkedPlayer`), and chat views check membership.
4. Data is read and written through Django models. Encrypted fields encrypt on save and decrypt on read.

## The core flow: note to approved records

```
note ──► /api/extract ──► Private mode on?  ── yes ──► code-only drafts (low confidence, "found by code")
                               │ no
                               ▼
              health/insurance sentences held back (setting, on by default)
              names → codes ──► Aivana (JSON Schema) ──► codes → names
                               ▼
              normalize_records: quote must be in the note · player must attend · dates by code ·
              group fan-out · "Check who this is about" · at most one corrective call
                               ▼
              draft saved (ExtractionRun) ──► coach edits ──► Approve ──► Meeting + RecordEdit log
```

See [ai-extraction.md](ai-extraction.md) for the details.

## Frontend

- One Vite build and one `index.html`. `src/entry.js` picks the sign-in page, the coach workspace or the player app
  from the address, and adds the CSRF token to every change.
- No framework. Views are functions that render HTML strings. Every value from the server goes through an escaping
  helper, and the page's Content Security Policy allows only the app's own scripts.
- In development, Vite on port 5175 forwards `/api` and the WebSocket to Django on 8002. In production, Django serves
  the built files through WhiteNoise.

## Demo mode

`DEMO_MODE=1` turns on `accounts/demo.py`: made-up data reset at start and nightly, no uploads, deletes, invites or
sign-ups, Private mode forced on, calls hidden. Used by the Render deployment ([DEPLOY.md](../DEPLOY.md)).

## Design decisions

| Decision | Why |
|---|---|
| Django instead of the hackathon's FastAPI | Accounts, sessions, CSRF, migrations and an admin out of the box, for a multi-user app |
| SQLite | One file, no server to run, free hosting. Enough for one team. PostgreSQL is possible through `DATABASE_URL` (`requirements-postgres.txt`) but not tested |
| Meeting records stored as encrypted JSON | Records are always read and approved as a whole meeting; encryption of the whole body is simpler than per-column. Cost: no SQL queries inside records |
| Code computes dates, counts and status | These must be exact and repeatable; the model is not reliable for them |
| Vanilla JS | Small, no build-time framework to learn for a short hackathon; tested with the Node test runner |
