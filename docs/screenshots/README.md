# Screenshots

All pictures come from the **online-demo build** (`DEMO_MODE=1`, page built with `VITE_DEMO_MODE=1`) after
`manage.py reset_demo`, so every name, note and date is made up. The demo build has no university logo and shows the
"Demo with made-up data" note at the bottom.

They are made by `frontend/e2e/screenshots.spec.js` (skipped in normal test runs). To make them again:

```powershell
# 1. Build the demo page and start a demo server on port 8010 (see DEPLOY.md for the variables).
# 2. From frontend/:
$env:SCREENSHOTS = "1"; $env:E2E_BASE_URL = "http://127.0.0.1:8010"; npx playwright test e2e/screenshots.spec.js
```

Desktop pictures are 1440 x 900 at 2x. Phone pictures are 390 x 844 at 3x.

| File | What it shows |
|---|---|
| desktop-01-sign-in.png | Demo sign-in: "View as coach" or "View as player", no password |
| desktop-02-coach-home.png | Coach home: new note, calendar, next game and upcoming events |
| desktop-03-review-drafts.png | A meeting note and the drafts found in it, with the source sentence highlighted and a "Check this" hint |
| desktop-04-homework-board.png | Homework board: late and open items, group homework with per-player progress |
| desktop-05-players.png | Player list with filters |
| desktop-06-schedule.png | Team schedule |
| desktop-07-film-room.png | Film room |
| desktop-08-strategy-board.png | Strategy board with a made-up opponent |
| desktop-09-chat.png | Team chat |
| desktop-10-privacy-settings.png | Privacy settings: Private mode, holding back health and insurance sentences, draft retention |
| phone-01-player-home.png | Player app home |
| phone-02-player-homework.png | Player's homework list |
| phone-03-player-calendar.png | Player's calendar |
| phone-04-player-chat.png | Player chat |
| phone-05-coach-home.png | Coach home on a phone |

In the demo, Private mode is on, so the drafts in `desktop-03` were found by the built-in code rules, not by Aivana. The
page says so ("Found by code · AI is off").
