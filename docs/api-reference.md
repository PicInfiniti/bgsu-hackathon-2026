# API reference

[Back to README](../README.md)

Generated from the Django URL list (`backend_django/falcon/urls.py` and each app's `urls.py`) on 2026-12-13.
All routes take and return JSON unless noted. Changes (POST, PUT, PATCH, DELETE) need the CSRF token from `/api/auth/csrf`
in the `X-CSRFToken` header, and a signed-in session cookie.

**Who may call it** is enforced on the server twice: by `ApiAccessMiddleware` and by the view's own permission check.
`test_security_suite.py` reads this same URL list and checks every route for visitors, players and the coach.

Errors are JSON `{"detail": "..."}` with a plain-language message. AI routes answer with a friendly "AI is off" message
(and a `kind` such as `private`, `out_of_tokens`, `busy`, `key`, `unavailable`) instead of the raw provider error.

WebSocket: `/api/chat/ws` (signed-in members only): live chat messages and call signalling.

## Accounts and team

| Route | Methods | Who may call it |
|---|---|---|
| `/api/health` | see view | Anyone |
| `/api/auth/csrf` | see view | Anyone |
| `/api/auth/login` | see view | Anyone |
| `/api/auth/demo` | see view | Anyone |
| `/api/auth/join` | see view | Anyone |
| `/api/auth/logout` | see view | Anyone |
| `/api/auth/me` | see view | Anyone |
| `/api/auth/tour` | see view | Coach or player |
| `/api/team/accounts` | GET | Coach |
| `/api/team/accounts/<int:user_id>` | PATCH | Coach |
| `/api/team/invites` | GET, POST | Coach |
| `/api/team/invites/<str:code>/revoke` | POST | Coach |

## Player data and sharing

| Route | Methods | Who may call it |
|---|---|---|
| `/api/me` | GET | Coach or player (player: own data) |
| `/api/me/homework` | GET | Coach or player (player: own data) |
| `/api/me/calendar` | GET | Coach or player (player: own data) |
| `/api/me/notes` | GET, POST | Coach or player (player: own data) |
| `/api/me/notes/<int:note_id>` | PUT, DELETE | Coach or player (player: own data) |
| `/api/me/films` | GET | Coach or player (player: own data) |
| `/api/me/strategy` | GET | Coach or player (player: own data) |
| `/api/me/strategy/<str:board_id>` | GET | Coach or player (player: own data) |
| `/api/team/shares` | GET | Coach |
| `/api/team/shares/<str:kind>/<str:item_id>` | PUT | Coach |

## Meetings and homework

| Route | Methods | Who may call it |
|---|---|---|
| `/api/meta/categories` | GET | Coach |
| `/api/meetings` | GET, POST | Coach |
| `/api/extract` | POST | Coach |
| `/api/notes/<int:note_id>/meeting` | GET | Coach |
| `/api/meetings/import` | POST | Coach |
| `/api/meetings/<str:meeting_id>/items/<str:item_id>` | PATCH | Coach |

## Notebook and settings

| Route | Methods | Who may call it |
|---|---|---|
| `/api/notes` | GET, POST | Coach |
| `/api/notes/<int:note_id>` | GET, PATCH, DELETE | Coach |
| `/api/notes/<int:note_id>/attachments/<int:attachment_id>` | GET | Coach |
| `/api/notes/<int:note_id>/versions` | GET, POST | Coach |
| `/api/notes/<int:note_id>/versions/<int:version_id>/restore` | POST | Coach |
| `/api/notes/<int:note_id>/move` | POST | Coach |
| `/api/folders` | GET, POST | Coach |
| `/api/folders/<int:folder_id>` | PATCH, DELETE | Coach |
| `/api/settings` | GET, PATCH | Coach |
| `/api/players/status` | GET | Coach |
| `/api/players/<player_id>/development` | GET | Coach |
| `/api/notifications` | GET | Coach |
| `/api/notifications/read` | POST | Coach |

## Roster

| Route | Methods | Who may call it |
|---|---|---|
| `/api/players` | GET, POST | Coach |
| `/api/players/<player_id>` | PATCH | Coach |
| `/api/players/<player_id>/next-season` | POST | Coach |

## Schedule

| Route | Methods | Who may call it |
|---|---|---|
| `/api/events` | GET, POST | Coach |
| `/api/events/upcoming` | GET | Coach |
| `/api/events/export.ics` | GET | Coach |
| `/api/schedule/search` | GET | Coach |
| `/api/schedule/checklist` | GET | Coach |
| `/api/events/<int:event_id>` | GET, PATCH, DELETE | Coach |
| `/api/events/<int:event_id>/played` | GET, PUT | Coach |

## Film room

| Route | Methods | Who may call it |
|---|---|---|
| `/api/films` | GET, POST | Coach |
| `/api/films/<int:film_id>` | GET, PATCH, DELETE | Coach |
| `/api/films/<int:film_id>/upload` | POST | Coach |
| `/api/films/<int:film_id>/convert` | POST | Coach |
| `/api/films/<int:film_id>/stream` | GET | Coach or player (player: shared film only) |
| `/api/films/<int:film_id>/clips` | GET, POST | Coach |
| `/api/clips` | GET | Coach |
| `/api/clips/<int:clip_id>` | PATCH, DELETE | Coach |
| `/api/playlists` | GET, POST | Coach |
| `/api/playlists/<int:playlist_id>` | PUT, DELETE | Coach |
| `/api/films/<int:film_id>/notes` | GET, POST | Coach |
| `/api/film-notes` | GET | Coach |
| `/api/film-notes/<int:note_id>` | PATCH, DELETE | Coach |
| `/api/film-notes/<int:note_id>/homework` | POST | Coach |
| `/api/films/<int:film_id>/recap` | POST | Coach |
| `/api/clips/<int:clip_id>/grades/bulk` | POST | Coach |
| `/api/clips/<int:clip_id>/grades` | GET | Coach |
| `/api/clips/<int:clip_id>/grades/<str:player_id>` | PUT, DELETE | Coach |
| `/api/films/<int:film_id>/grade-summary` | GET | Coach |
| `/api/films/<int:film_id>/summary/<str:player_id>` | PUT | Coach |
| `/api/players/<player_id>/film-summary` | GET | Coach |
| `/api/diagrams` | GET, POST | Coach |
| `/api/diagrams/<int:diagram_id>` | GET, PUT, DELETE | Coach |
| `/api/diagrams/<diagram_id>/<kind>.png` | GET | Coach |
| `/api/position-skills/<str:position>` | GET, PUT | Coach |
| `/api/players/<player_id>/skill-checks` | GET, POST | Coach |
| `/api/skill-checks/<int:check_id>` | DELETE | Coach |
| `/api/next-game` | GET | Coach |
| `/api/watch-list/repeats` | GET | Coach |
| `/api/film-packs` | GET, POST | Coach |
| `/api/film-packs/<int:pack_id>/revoke` | POST | Coach |
| `/api/pack/<str:token>` | GET | Anyone with the pack link |
| `/api/pack/<str:token>/watched` | POST | Anyone with the pack link |
| `/api/pack/<token>/diagrams/<diagram_id>.png` | GET | Anyone with the pack link |

## Strategy boards

| Route | Methods | Who may call it |
|---|---|---|
| `/api/strategy-boards` | GET, POST | Coach |
| `/api/strategy-boards/<str:board_id>` | GET, PUT | Coach |

## Chat and calls

| Route | Methods | Who may call it |
|---|---|---|
| `/api/chat/call-config` | GET | Coach or player |
| `/api/chat/people` | GET | Coach or player |
| `/api/chat/chats` | GET | Coach or player |
| `/api/chat/unread` | GET | Coach or player |
| `/api/chat/direct` | POST | Coach or player |
| `/api/chat/groups` | POST | Coach or player |
| `/api/chat/chats/<int:chat_id>` | GET, PATCH | Coach or player (members only) |
| `/api/chat/chats/<int:chat_id>/members` | POST | Coach or player (members only) |
| `/api/chat/chats/<int:chat_id>/members/<int:user_id>` | DELETE | Coach or player (members only) |
| `/api/chat/chats/<int:chat_id>/messages` | GET, POST | Coach or player (members only) |
| `/api/chat/messages/<int:message_id>` | DELETE | Coach or player (members only) |
| `/api/chat/messages/<int:message_id>/report` | POST | Coach or player (members only) |
| `/api/chat/block/<int:user_id>` | POST | Coach or player |
| `/api/chat/shareable` | GET | Coach or player |
| `/api/team/chat-reports` | GET | Coach |
| `/api/team/chat-reports/<int:report_id>/resolve` | POST | Coach |

## AI features

| Route | Methods | Who may call it |
|---|---|---|
| `/api/notes/transcribe` | POST | Coach |
| `/api/notes/clean-transcript` | POST | Coach |
| `/api/notes/<int:note_id>/summarize` | POST | Coach |
| `/api/assistant/message` | POST | Coach |
| `/api/assistant` | POST | Coach |
| `/api/players/<player_id>/prep` | GET, POST | Coach |
| `/api/voice/separate` | POST | Coach |
| `/api/ai-usage` | GET | Coach |
| `/api/ai/status` | GET, POST | GET: coach or player. POST: coach |

Methods shown as "see view" are plain Django views that accept GET for reads and POST for changes; see `accounts/views.py`.

The Django admin is at `/admin/` and is for staff accounts only; players are redirected to its sign-in page.
