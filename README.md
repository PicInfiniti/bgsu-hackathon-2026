# Falcon Follow-up

**A football coaching and player development workspace.**

A coach writes a meeting note. Falcon Follow-up finds the homework, feedback and praise in it and drafts one record per player.
The coach checks every draft against the original sentence and approves it. Then the app keeps track of what each player
was asked to do, and by when.

Built for the 2026 BGSU ACM/ACM-W Hackathon (Project A: Coach Meeting Tracker) by team picInfiniti.
The AI features use the [Aivana](https://aivana.ai) API. **All players, notes and data in this repository are made up.**

> Branches: `public-demo` (this branch) is the Django version described here. The original hackathon submission
> (FastAPI) is on `main`. See [docs/hackathon.md](docs/hackathon.md).

## The problem

Coaches meet players one-on-one, by position group and as a whole team. Across a season it gets hard to remember who was
asked to watch which film, who needs work on what, and who was praised. Notes end up in notebooks, phones and email.

## What it does

1. **Write the note** the way you would anyway: type it, dictate it, or write with a pen. Players named in the note are added
   to the meeting.
2. **Find homework.** Aivana drafts records: the player, what to do, the deadline, feedback or praise, and the exact
   sentence from the note that supports it. Deadlines like "by Friday" are worked out by code, not by the AI.
3. **Review before saving.** Each draft sits next to its source sentence. The coach edits, removes or adds records. Nothing
   is saved until the coach presses Approve. Drafts that may be about a different player say "Check who this is about".
4. **Follow up.** Homework appears on the homework board, on each player's page and in the player's own app. The coach marks
   work done after talking it over, and gets a preparation brief before the next meeting.

Around that core: a notebook, a team schedule, a film room, strategy boards, team chat, and a player portal.

![Reviewing drafts next to the note they came from (made-up demo data)](docs/screenshots/desktop-03-review-drafts.png)

More pictures, desktop and phone: [docs/screenshots](docs/screenshots/README.md).
Full list, with the test behind each line: [docs/features.md](docs/features.md).

## What works today

Status words follow [docs/features.md](docs/features.md): *implemented* means the code is here, *tested* means an automated
test covers it, *browser-tested* means a Playwright test drives the real page.

| Area | Status |
|---|---|
| Meeting note → AI drafts → coach review → approve | Implemented, tested, browser-tested |
| Homework board, player timelines, player sees own homework | Implemented, tested, browser-tested |
| Coach and player accounts, invite codes, server-side access rules | Implemented, tested, browser-tested |
| Private mode (no AI calls; on by default) with code-only drafts | Implemented, tested, browser-tested |
| Notebook, schedule, film room, strategy boards, chat | Implemented, tested (most also browser-tested) |
| Voice and video calls | Implemented; works on one network. Calls across the internet need a TURN relay (planned) |
| Needs-a-follow-up dashboard, team-level Ask, calendar sync, multi-team | Planned: [docs/roadmap.md](docs/roadmap.md) |

## How the AI is used

Aivana is called only from the server. The browser never sees the key.

| Feature | Aivana call | What code does instead of the AI |
|---|---|---|
| Find homework in a note | Structured JSON output with a JSON Schema | Checks each quote is really in the note, matches players to the roster, resolves dates, flags problems |
| Preparation brief | Streamed text | Picks the player's recent approved records; leaves out health and insurance |
| Ask Aivana (side panel) | Structured answer with sources | Picks at most 12 relevant approved records |
| Note recap, photo-to-text, transcript clean-up, film recap | Structured JSON | Validates the answer; spoken jersey numbers are turned into names by code |

What the AI does **not** do: count, sort, compute dates, decide what is overdue, or save anything. A person approves every record.

Details: [docs/ai-extraction.md](docs/ai-extraction.md).

## Privacy

- **Private mode is on by default.** No AI call is made. Homework is drafted by code and added by hand.
- With Private mode off, **player names, nicknames and jersey numbers are replaced by codes** before anything is sent, and
  mapped back on the server.
- **Health and insurance sentences stay on the server** before a note is sent for extraction (a setting, on by default). Records
  about health or insurance are never sent to Ask or to the preparation brief, and players don't see them.
- **Access is enforced on the server**, not only hidden in the page. A test checks every route in the app.
- Names, emails, notes, meeting records and chat are **encrypted at rest** when `DATA_ENCRYPTION_KEY` is set.
- Unapproved drafts can be deleted automatically after a set number of days (off by default).

Details and limits: [docs/privacy-and-security.md](docs/privacy-and-security.md).

## Accuracy, measured

Measured on the team's own 19 made-up meetings (86 reference records, 69 homework items), using one saved Aivana run.
Full method and intervals: `docs/extraction-benchmark.md` and the team's statistics report.

| Measure | Result |
|---|---|
| Homework items found | 69 of 69 |
| Suggested records that were right | 80 of 119 (67%). Most extra ones repeat a homework item as feedback |
| Right player, when the quote matched | 83 of 84 |
| Ask Aivana check questions | 39 of 39 |
| Code-only drafts (AI off) | 10 of 69 homework items. A safety net, not a replacement |

**Limits:** the notes and answers were written by the team that built the app; the samples are small; it is one saved run.
The AI's confidence labels turned out to be unreliable ("high" was right 60% of the time), so the review screen doesn't
show them; a draft says "Check this" only when there is a concrete reason.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, Django 5, Django REST Framework, Channels and Daphne (WebSocket chat) |
| Database | SQLite (one file). Fernet field encryption |
| Frontend | Vanilla JavaScript, Sass, Vite. No framework |
| AI | Aivana API (`api.aivana.ai/v1`), server-side only |
| Tests | pytest, Node test runner, Playwright, Python unittest |

Architecture: [docs/architecture.md](docs/architecture.md). Data model: [docs/database.md](docs/database.md).
API: [docs/api-reference.md](docs/api-reference.md).

## Quick start

You need Git, Python 3.12+ and Node.js 22+. No Aivana key is needed to try it.

```powershell
git clone https://github.com/PicInfiniti/bgsu-hackathon-2026.git falcon-follow-up
cd falcon-follow-up
git checkout public-demo
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend_django\requirements.txt
Copy-Item backend\.env.example backend\.env   # then fill in DJANGO_SECRET_KEY (see docs/installation.md)
cd backend_django; ..\.venv\Scripts\python.exe manage.py migrate; ..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8002
```

In a second window: `cd frontend; npm ci; npm run dev`, then open http://127.0.0.1:5175/login.

The full steps, tested on Windows from a fresh clone, with macOS and Linux commands and the demo accounts:
[docs/installation.md](docs/installation.md).

## Tests

| Suite | Command | Count |
|---|---|---|
| Django (API, access rules, isolation, Private mode, encryption) | `cd backend_django; pytest` | 115 |
| Frontend units | `cd frontend; npm test` | 98 |
| Browser (coach and player workflows, phone layout, accessibility) | `cd frontend; npm run e2e` | 17 |
| Shared helper modules | `python -m unittest discover -s tests` | 176 |

All of them run in GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) with no secrets, together with
pip-audit, npm audit and a gitleaks secret scan. More: [docs/testing.md](docs/testing.md).

## Online demo

A free, locked-down demo with made-up data can be put on Render (free plan, SQLite, no AI key, data reset every night).
Steps: [DEPLOY.md](DEPLOY.md).

## Known limits

- One team per installation.
- Calls across the internet need a TURN relay, which isn't set up.
- AI accuracy was measured only on the team's own made-up notes.
- The first-run demo accounts on a local install use a public password: for trying the app only.
- macOS and Linux installs are not yet tested.

## Documentation

| Page | Contents |
|---|---|
| [installation.md](docs/installation.md) | Setup, demo accounts, troubleshooting |
| [features.md](docs/features.md) | Every feature with its status and test |
| [architecture.md](docs/architecture.md) | How the pieces fit |
| [ai-extraction.md](docs/ai-extraction.md) | Prompts, schema, checks, fallbacks |
| [api-reference.md](docs/api-reference.md) | Every route and who may call it |
| [database.md](docs/database.md) | Tables, encrypted fields, migrations |
| [privacy-and-security.md](docs/privacy-and-security.md) | Threat model, controls, limits |
| [testing.md](docs/testing.md) | How to run each suite and what it covers |
| [roadmap.md](docs/roadmap.md) | Planned work, in priority order |
| [hackathon.md](docs/hackathon.md) | The hackathon brief, levels and the original build |
| [AUDIT.md](docs/AUDIT.md) | Code audit results |
| [screenshots/](docs/screenshots/README.md) | Desktop and phone pictures from the demo |
| [demo-video-plan.md](docs/demo-video-plan.md) | 3 to 5 minute demo script |

Also: [CHANGELOG.md](CHANGELOG.md), [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md).

## Team

Team picInfiniti, 2026 BGSU ACM/ACM-W Hackathon:

- **Salma Hasannejad**
- **Mohammad Javad Moghaddas Mehr**

Thanks to the hackathon organizers and to Aivana for API access.

## License and contact

**All rights reserved.** Copyright (c) 2026 Salma Hasannejad and Mohammad Javad Moghaddas Mehr (team picInfiniti).
The code is published to be read and the online demo is free to use, but copying, redistributing, modifying, or
building derivative or commercial products from it needs written permission. See [LICENSE](LICENSE). Third-party
components keep their own licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

For licensing permissions, commercial use, collaboration and project inquiries, contact **Salma Hasannejad**:

- Email: [salmahasannejad70@gmail.com](mailto:salmahasannejad70@gmail.com)
- GitHub: [FlowerSalma](https://github.com/FlowerSalma)
- LinkedIn: [salma-hasannejad](https://www.linkedin.com/in/salma-hasannejad)
