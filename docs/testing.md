# Testing

[Back to README](../README.md)

No suite needs an Aivana key or real data. AI answers are mocked, replayed from a saved run, or blocked by Private mode.
The Django tests remove `AIVANA_API_KEY` and `DATA_ENCRYPTION_KEY` from their environment, so they never use the keys on
your computer.

## Suites

| Suite | Where | Run (from the repository root) | Count on 2026-12-13 |
|---|---|---|---|
| Django | `backend_django/tests/` | `cd backend_django; ..\.venv\Scripts\python.exe -m pytest -q` | 115 passed |
| Frontend units | `frontend/test/` | `cd frontend; npm test` | 98 passed |
| Browser (Playwright) | `frontend/e2e/` | see below | 17 passed |
| Shared helpers | `tests/` | `python -m unittest discover -s tests -p "test_*.py"` (needs `backend/requirements-dev.txt`) | 176 passed |
| Build | `frontend/` | `npm run build` | OK |

## Security and isolation suite

`backend_django/tests/test_security_suite.py` reads the route list from Django itself, so a new route is checked without
editing the test.

| Test | Checks |
|---|---|
| Visitors | Every route except sign-in, health and film-pack links answers 401 or 403 |
| Players | Every coach route answers 403 for a player, for GET, POST, PUT and DELETE |
| Coach | Every coach route opens (members-only chat routes aside) |
| Isolation | Players can't read each other's notes, homework, chats, film or boards; health records are hidden from them; a newly added player sees only their own data |
| Private mode | All 8 AI routes make zero network calls |
| Name codes | Payloads that would go to Aivana contain no player names |
| Encryption | A marker written through the app is not found in any table of the database file |
| Accuracy replay | The saved Aivana run still scores 80/119 records and 69/69 homework items |

## Browser tests

The browser tests start from an empty, throw-away database with made-up accounts.

```bash
scripts/e2e-server.sh 8020 .venv/Scripts/python.exe     # Git Bash on Windows; .venv/bin/python on macOS or Linux
```

Then, in another window:

```powershell
cd frontend
$env:E2E_PASSWORD = "<the demo password from docs/installation.md>"
$env:E2E_CHANNEL = "msedge"      # or leave empty after: npx playwright install chromium
npm run e2e
```

They cover: writing a meeting note and approving the drafts, the homework board, the roster, the schedule and the player
calendar, chat between coach and player, sharing film and boards, the notebook, Ask Aivana, settings, invite codes, a
player being refused every coach area, the phone layout of every coach and player page at 390 px, and an axe-core
accessibility scan (WCAG 2.1 A and AA) of the sign-in page and every coach and player page.

Speaker grouping has its own browser test, skipped unless you give it a synthetic meeting. It plays the meeting into
the page through the browser's fake microphone, runs the real models, and checks the groups against the meeting's
`.rttm` file. Only the browser's speech-to-text is replaced (it needs Google's or Microsoft's service).

```powershell
python scripts/get_speaker_models.py          # once; then npm run build
$env:SPEAKER_WAV = "C:\path\to\B_three_clean.wav"   # with B_three_clean.rttm beside it
npx playwright test e2e/speaker-grouping.spec.js
```

Results on 2026-12-15 (Edge, held-out synthetic meetings): three clean voices 30/30 lines in the right group; three
voices with interruptions 25–26/30 (it varies a little between runs, because the audio plays in real time); two similar men's voices 22/24. The right number of groups each time.

## Extraction benchmark

```powershell
.venv\Scripts\python.exe scripts\benchmark_extraction.py --replay docs\benchmarks\football-v2-r4-2026-11-21.json --output $env:TEMP\replay.json
```

Replays the saved Aivana answers with no tokens. A live run (`--live`) needs a key and makes at most 38 calls.
See [extraction-benchmark.md](extraction-benchmark.md).

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request, with no secrets:

1. Backend: Django tests and shared-helper tests on Python 3.12.
2. Frontend: unit tests and build on Node 22.
3. Browser: builds the page, starts a throw-away server, runs the Playwright tests in Chromium.
4. Dependency audit: `pip-audit` for both requirements files, `npm audit --audit-level=high`.
5. Secret scan: gitleaks.

Every step was run by hand on a fresh clone on 2026-12-13 (Windows, Python 3.12). The workflow itself runs on GitHub once
the branch is pushed.

## Not automated

- A live Aivana call on the Django version (live runs were made on the original build on 2026-11-21).
- Voice dictation (browser speech recognition) and calls between two computers.
- Screen-reader testing (the axe-core scan checks the markup, not the experience).
