# Changelog

Dates are when the work was committed. The current version is on the `public-demo` branch; the hackathon submission is
on `main`.

## Unreleased: consolidation (December 2026)

- **Online demo: prepared AI results only, and speaker-model credits.** The demo's Mode is fixed to "Prepared results ·
  no live AI", and the banner says so. CAM++ is credited under CC BY 4.0 (checked against WeSpeaker's and VoxCeleb's
  licence pages) in `/speaker-models/NOTICE.txt`, the Voice tab and `THIRD_PARTY_NOTICES.md`.

- **Online demo: a private copy per visitor.** "View as coach" / "View as player" now gives each browser its own
  copy of the made-up team (a small SQLite file), so visitors never see each other's changes. "Reset my demo" in the
  banner restores it. At most 40 copies, each deleted after 2 hours unused and at every reset; chat polls instead of
  using a WebSocket. Tested locally (Django tests and an Edge check with two visitors); not deployed.

- **Speaker grouping in the Voice tab (Experimental, opt-in, on the coach's device).** The page records the
  microphone locally, groups voices in a Web Worker (Silero VAD + CAM++ with onnxruntime-web), and gives each dictated
  line a "Speaker N" group that the coach names. Consent is asked for every recording; no audio or voice data is
  uploaded or stored. Models are set up with `scripts/get_speaker_models.py` (free, pinned SHA-256, not committed);
  the Docker build fetches them the same way, so the online demo has them. Tested on synthetic voices only: Edge browser test 30/30, 25–26/30 and 22/24 lines in
  the right group. Volunteer test kit: `docs/volunteer-voice-test.md`, `scripts/score_voice_groups.py`.

Focus: make what exists reliable, tested and documented. No large new features.

**Added**
- Security and isolation test suite: every route checked for visitors, players and the coach; cross-player isolation;
  zero Aivana calls with Private mode on, on all 8 AI routes; no player names in AI payloads; encryption at rest; accuracy replay.
- Browser tests (Playwright) for the coach and player workflows and the phone layout.
- GitHub Actions CI: backend, frontend, browser tests, pip-audit, npm audit and a gitleaks secret scan, with no secrets.
- "Check who this is about": marks a draft whose quote is about a different player.
- Privacy settings: health and insurance sentences stay on the server before extraction (on by default); unapproved drafts
  can be deleted after a set number of days (off by default).
- Content Security Policy on the app page; a limit on wrong invite codes.
- Documentation: installation (tested on Windows from a clean clone), features with their tests, architecture, AI extraction,
  API reference, database, privacy and security, testing, roadmap, hackathon; this changelog, SECURITY.md and CONTRIBUTING.md.

**Changed**
- The review screen no longer shows the AI's confidence as green, amber or red. Measured on the saved run, "high" was right
  only 60% of the time, so the colours suggested more certainty than there was. A draft now says **Check this** only when
  there is a reason (a warning, a low label, or "Check who this is about").
- Accessibility: text colours darkened to meet WCAG AA contrast; buttons and badges named by their visible text. An
  axe-core scan of every page is part of the browser tests and finds no problems.
- The sign-in page said "Never shared with AI"; it now says what is true: Private mode is on by default.
- One name everywhere: Falcon Follow-up, a football coaching and player development workspace.
- Ask Aivana skips records with a health or insurance topic, as the player app and the preparation brief already did.
- The online demo encrypts its made-up data with a fresh key at every start.
- Tests no longer read the keys in a local `backend/.env`.

**Fixed**
- Find homework with Private mode on now falls back to code-only drafts instead of an error.
- Quick page switches in the player app could show the wrong page.
- Unused code left from the FastAPI-to-Django move was removed.
- The coach home no longer shows an old red "Configure backend/.env" notice. Whether AI is available is shown in the header.
- The Voice tab now says plainly that Chrome sends dictation audio to Google and Edge to Microsoft, and that typing
  keeps everything local. Private mode does not cover browser dictation; docs/privacy-and-security.md says so.
- The player menu no longer shows "Health — soon"; the page is on the roadmap.
- Calls and the two-microphone voice split are marked experimental, and the split says it gives audio tracks, not text.
- **The app no longer grades players.** Film "Quick grade" is now "Play checks": ✓ did the assignment, ✗ missed it, and
  what happened, with a "go over together" list instead of a percentage and an 80% target. Technique/Effort marks are no
  longer shown. Skill checks are written observations instead of 1–5 scores. Film packs never show a grade. "Attitude"
  is no longer a program standard. Ask Aivana and the preparation brief are told never to grade, rank or compare
  players. Older numbers stay in the database; nothing was deleted.
- **Repository clean-up (new commit, history unchanged).** Removed the organizers' e-mails and hackathon PDFs
  (`sources/`), the coding-assistant notes and build prompts (`AGENTS.md`, `AGENTS_SALMA.md`,
  `docs/build-prompt.md`, `docs/film-room-prompt.md`), and the personal support addresses. The Help page's support
  address is now set at build time (`VITE_SUPPORT_EMAIL`); with none set, the card is hidden. Team credits unchanged.
- **$0 budget safeguards.** Hard AI token limits can be set only in the server's environment
  (`AI_HARD_LIMIT_TOKENS`, `AI_DAILY_LIMIT_TOKENS`). They stop calls before anything is sent, cannot be raised from
  Settings, and fail closed. The online demo blocks every AI call unless the server explicitly allows it with both
  limits set; `render.yaml` keeps it off. DEPLOY.md says never to add a payment method, so Render suspends instead
  of billing at its free limits.
- Speaker grouping from one microphone was evaluated as a separate browser prototype on synthetic voices
  (docs/diarization-evaluation.md). It is not part of the app yet.
- Four low-contrast spots found when more data is on screen were fixed; video players from YouTube and Vimeo are left out
  of the accessibility scan (third-party pages).

**Docs**
- Screenshots of the demo (desktop and phone, made-up data) in `docs/screenshots/`, with the script that makes them.
- A 3 to 5 minute demo video plan in `docs/demo-video-plan.md`.

## Earlier in December 2026

- Online demo mode for a free Render deployment: made-up data reset nightly, locked down, Private mode forced on.
- Phone and tablet layout; Type, Voice, Pen and Photo switcher in notes.
- Out-of-tokens handling: friendly AI-off messages, a token budget that stops calls, notices at 80% and 95%.
- Guided tour per account.

## November 24–26, 2026: Django version

- Moved from FastAPI to Django 5 area by area, then removed the temporary bridge.
- Coach and player accounts with Argon2 passwords, invites, sessions with CSRF, sign-in limits, server-side access rules.
- Player app: own homework, calendar, private notes, shared film and boards.
- Team chat with groups, block and report; voice and video calls between browsers.
- Encryption at rest, Private mode, and name codes before any AI call.
- AI usage card and token budget. Import of the original database.

## November 20–21, 2026: hackathon submission (`main`)

- Meeting notes to coach-approved records with Aivana structured output; source quotes, date rules and group fan-out in code.
- Player timelines, homework board, Ask with sources, streamed preparation brief.
- Notebook, schedule, film room, playboard and strategy boards.
- Photo-to-text, voice dictation, calendar export, and a known-answer extraction benchmark.
