# Database

[Back to README](../README.md)

SQLite, one file: `backend_django/falcon.sqlite3` by default, or the path in `DATABASE_URL`. Schema changes are Django
migrations (`python manage.py migrate`). Fields marked 🔒 are encrypted with Fernet (`enc:v1:` prefix) when
`DATA_ENCRYPTION_KEY` is set; without the key they are stored as plain text.

## Tables

| App | Table | Holds | Encrypted fields |
|---|---|---|---|
| accounts | `accounts_team` | The team | — |
| accounts | `accounts_user` | Coach and player accounts, role, linked player, tours | 🔒 email, name. `email_key` is a SHA-256 of the lower-case email, for sign-in look-ups |
| accounts | `accounts_invite` | Invite codes, expiry, who used them | — |
| roster | `roster_player` | Players: number, position, group, season, active | 🔒 first and last name, nickname, photo |
| meetings | `meetings_meeting` | Approved meetings with their records (JSON) | 🔒 body |
| meetings | `meetings_extractionrun` | Drafts and the raw AI answer, before approval | 🔒 body |
| meetings | `meetings_recordedit` | Edit log: what the coach changed before approving | 🔒 field changes |
| notes | `notes_note`, `notes_noteversion` | Notes and saved versions | 🔒 title, body, summary, speaker segments |
| notes | `notes_folder`, `notes_noteattachment`, `notes_inkstroke` | Folders, photo files (path only), pen strokes | — |
| notes | `notes_setting` | Settings (privacy, budget, team, calendar) | — |
| notes | `notes_notification` | The bell | 🔒 text |
| schedule | `schedule_event`, `schedule_gamelist`, `schedule_gameplayer` | Events and "Who played?" lists | — |
| film | `film_film`, `film_clip`, `film_playlist`, `film_playlistclip` | Films, clips, cut-ups | — |
| film | `film_filmnote`, `film_filmsummary` | Coach film notes and per-player summaries | 🔒 text, coaching points, work on, summary |
| film | `film_quickgrade`, `film_skillcheck` | The coach's per-play checks (✓/✗ and what happened) and written skill observations. Old 1–5 numbers and Technique/Effort marks stay in the table but are no longer shown or sent anywhere | 🔒 skill-check reason |
| film | `film_playdiagram`, `film_diagramplayer`, `film_positionskill` | Playboard drawings, skill lists | — |
| film | `film_filmpack` | Read-only film links for players (token, expiry) | — |
| boards | `boards_board` | Strategy boards with a revision number | 🔒 body |
| chat | `chat_chat`, `chat_member`, `chat_message`, `chat_block`, `chat_report` | Chats, members, messages, blocks, reports | 🔒 chat name, message body and attachment, report reason |
| features | `features_share`, `features_playernote` | What is shared with players; players' private notes | 🔒 player note body |
| ai | `ai_aiusage` | Tokens per AI call, for the usage card and budget | — |

Players are referred to by roster id (`p01`, `p02`, ...) across tables.

## Why meeting records are JSON

A meeting and its records are always read, reviewed and approved together, and the whole body is encrypted as one
value. The cost: records can't be queried with SQL, so filters run in Python after decryption. That is fine for one team
(hundreds of meetings), and would need a records table for larger installs.

## Keys

- **`DATA_ENCRYPTION_KEY`**: a Fernet key. Back it up: without it the encrypted fields can't be read. Reading data written with
  a different key stops with "DATA_ENCRYPTION_KEY does not match the stored data"; nothing is overwritten.
- To encrypt a plain database from the original FastAPI build (`backend/coach.sqlite3`):
  `python scripts/encrypt_existing_data.py` (makes a backup copy first). The Django tables encrypt as they are written.

## Moving data from the original FastAPI build

`python manage.py import_fastapi_db` copies the old SQLite file into the Django tables
from a read-only copy. Passwords keep working and are upgraded to Argon2 at the next sign-in. A test checks this round
trip (`test_import.py`).

## Backups and resets

- Back up by copying the `.sqlite3` file while the server is stopped, together with the files folder.
- The online demo resets itself (`manage.py reset_demo`); never point that command at real data.
