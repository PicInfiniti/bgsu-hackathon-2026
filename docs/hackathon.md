# The hackathon

[Back to README](../README.md)

Falcon Follow-up started at the **2026 BGSU ACM/ACM-W Hackathon** (November 20–21, 2026), Project A: Coach Meeting
Tracker. The organizers' brief and Aivana API guide were given to participants and are not republished here.

## The brief, in short

Help a football coach turn meeting notes into structured records per player (feedback, homework, deadlines), using the
Aivana API, with the coach in control. Level 1 is required; any of the Level 2 and Level 3 additions may be added.

## Coverage

| Level | Asked for | In this repository |
|---|---|---|
| 1 Core | Meeting type, date and attendees; per-player extraction; review and approve; saved records; player timelines; open and overdue homework | All implemented and tested. The core flow is browser-tested |
| 2 Standard | Questions about players with sources; a streamed preparation brief; who hasn't been met recently | All three implemented and tested |
| 3 Advanced | Photo or handwriting input; calendar export; voice input; an accuracy test with known answers | All four implemented. The benchmark is a known-answer development test on the team's own made-up notes |

## Two versions

| | Hackathon submission | Current version |
|---|---|---|
| Branch | `main` | `public-demo` |
| Backend | FastAPI on port 8001 | Django 5 on port 8002 |
| Frontend | Vite on 5174 | Vite on 5175 (same vanilla JS code base, extended) |
| Accounts | Single local coach, demo sign-in | Coach and player accounts, invites, Argon2, server-side access rules |
| Added since | — | Player app, chat and calls, encryption at rest, Private mode, name codes, health filter, online demo mode, security and browser test suites, CI |

The Django version reuses the tested helper modules in `backend/` (extraction checks, dates, grouping, pseudonymization).
On the same saved Aivana answers, both versions produce exactly the same extraction results.

## Original materials

- Organizer brief and API guide: given to participants by the organizers (not republished in this repository)
- Practice data: `data/synthetic/` (made-up players and meetings written by the team)
- Saved Aivana run used for accuracy numbers: `docs/benchmarks/football-v2-r4-2026-11-21.json`
- Earlier QA notes from the hackathon weekend: `docs/history/qa-2026-11-20.md`, `docs/history/qa-2026-11-21.md`

## Team

Team picInfiniti: Salma Hasannejad and Mohammad Javad Moghaddas Mehr.
