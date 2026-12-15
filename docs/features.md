# Features and their status

This covers the Django version on the `public-demo` branch. Every status is backed by a test you can run, or a dated check by hand.
Nothing is marked as verified without one.

**Status words**
- **Implemented**: the code is in this branch.
- **Tested**: an automated test covers it. Tests run without an Aivana key; AI answers are mocked or replayed.
- **Browser-tested**: a Playwright test drives the real page against a throw-away server (`frontend/e2e`).
- **Checked by hand**: looked at in a browser on the date given, on made-up data.
- **Demo-only**: exists only to show the app without AI (prepared samples, or the online demo's limits).
- **Planned**: not built. Listed in `docs/roadmap.md`.

**Test references**
- `dj:` Django tests in `backend_django/tests/`. Run with `pytest`.
- `js:` frontend unit tests in `frontend/test/`. Run with `npm test`.
- `e2e:` browser tests in `frontend/e2e/`. Run with `npm run e2e`.
- `legacy:` tests of the shared helper modules in `tests/`. Run with `python -m unittest`.

## Accounts and access

| Feature | Status | Evidence |
|---|---|---|
| Coach and player sign-in, sessions, sign-out | Implemented, tested, browser-tested | dj: `test_accounts.py::test_logout_ends_the_session_and_me_reports_the_account`; e2e: every test signs in |
| Passwords hashed with Argon2; sign-in locked for 15 min after 5 failures | Implemented, tested | dj: `test_passwords_use_argon2_and_are_salted`, `test_five_failures_block_sign_in_for_fifteen_minutes` |
| Invite codes: a player joins once with the code from the coach | Implemented, tested, browser-tested | dj: `test_invites_link_players_and_cannot_be_reused`; e2e: `coach-player-workflows › invites` |
| Wrong invite codes limited (10 per 15 min) | Implemented, tested | dj: `test_audit_fixes.py::test_wrong_invite_codes_are_limited_per_address` |
| Server-side access rules: players reach only their own data | Implemented, tested, browser-tested | dj: `test_players_cannot_use_coach_routes_or_admin`, `test_routing.py::test_players_are_kept_to_their_own_pages`; e2e: `player-access › every coach area is refused` |
| CSRF on every change; strict page security policy | Implemented, tested | dj: `test_csrf_is_required_for_changes`, `test_security_headers`, `test_app_page_sends_a_strict_security_policy`. Checked by hand 2026-12-13: 0 policy violations on all coach and player pages of the demo build |
| Names, emails, notes, meetings and chat encrypted at rest (when `DATA_ENCRYPTION_KEY` is set) | Implemented, tested | dj: `test_emails_and_names_are_encrypted_at_rest`, `test_notes_routes_are_coach_only_and_encrypted`, `test_messages_are_encrypted_at_rest_and_never_reach_aivana` |
| Guided tours, shown once per account, Replay from Settings | Implemented, tested | dj: `test_tour_is_remembered_per_account_and_replay_forgets_it` |
| One team per installation | Implemented (limit) | Accounts, invites and chat are team-scoped; meetings, roster and film are shared by every coach on the install. Multi-team: planned |

## Meeting notes and homework (core workflow)

| Feature | Status | Evidence |
|---|---|---|
| Write a meeting note; players named in it are added as attendees | Implemented, browser-tested | e2e: `coach-meeting.spec.js` |
| Find homework: Aivana drafts records with a verbatim source quote | Implemented, tested (mocked and replayed) | dj: `test_extraction_draft_must_match_and_can_only_be_approved_once_over_http`; accuracy on a saved Aivana run: `STATS-REPORT.md` (69/69 homework found, 67% record precision). A live Aivana call was not re-run on the Django version |
| Review before saving: every record is checked, edited or removed; nothing is saved before Approve | Implemented, tested, browser-tested | dj: `test_meetings_notes.py::test_approval_completion_and_duplicates`; e2e: `coach-meeting.spec.js` |
| "Check who this is about": flags a quote that is about another player | Implemented, tested | dj: `test_attribution.py` (4 trap cases, 5 correct cases) |
| When AI is off (Private mode, no tokens, busy, no key), homework is drafted by code and can be added by hand | Implemented, tested, browser-tested | dj: `test_homework_falls_back_to_code_and_manual_entry_when_ai_is_off`, `test_private_mode_find_homework_uses_code_only_and_never_calls_aivana`; e2e: `coach-meeting.spec.js` |
| Shared instructions for groups, "Give to everyone in this meeting" | Implemented, tested | legacy: `test_grouping.py`; js: `shared-groups.test.js` |
| Deadlines resolved by code from the note's date | Implemented, tested | legacy: `test_extraction.py` |
| Homework board: filter, sort, mark done or reopen | Implemented, tested, browser-tested | dj: `test_approval_completion_and_duplicates`; js: `action-board.test.js`; e2e: `homework board › marks homework done` |
| The player sees their own homework; sensitive records are hidden from them | Implemented, tested, browser-tested | dj: `test_security_suite.py::test_homework_is_only_the_players_own_and_never_sensitive`; e2e: `coach-meeting.spec.js` (Jordan sees his homework, not Taylor's) |
| Prepared sample meetings, working with no AI | Demo-only, tested | js: `demo-extraction.test.js` |
| "Check this" hints on drafts instead of confidence colours | Implemented, tested | js: `review-state.test.js` (confidence is never shown as a level). The AI's labels were measured to be unreliable ("high" right 60%, "low" 83%), so a draft only says "Check this" when there is a reason: a warning, a low label, or "Check who this is about" |

## Notebook

| Feature | Status | Evidence |
|---|---|---|
| Notes with notebooks, folders, search, versions and restore | Implemented, tested, browser-tested | dj: `test_versions_keep_saves_and_restore_adds_a_version`, `test_folders_move_filter_search_archive_and_safe_delete`; e2e: `notes › saves a note and finds it with search` |
| Type, Voice, Pen and Photo input switcher (Alt+1–4) | Implemented, tested | js: `input-switch.test.js`. Checked by hand 2026-12-13 at 390 and 768 px |
| Pen strokes and photo attachments saved with the note | Implemented, tested | dj: `test_pen_strokes_and_photo_attachments_are_stored` |
| Reading handwriting or photos into text | Implemented (needs Aivana), tested (validation and Private mode only) | dj: `test_photo_to_text_validates_images_and_never_calls_ai_in_demo_or_private_mode`. Not verified with a live call on the Django version |
| Voice dictation (browser speech recognition); clean-up of spoken jersey numbers | Implemented, tested (clean-up only) | dj: `test_clean_transcript_turns_spoken_numbers_into_jerseys_in_code`, `test_voice_cleanup_with_private_mode_on_uses_code_only_and_never_calls_aivana`. Dictation depends on the browser and wasn't automated |
| Speaker labels (tapped by hand); splitting voices from a 2+ microphone WAV (Experimental: audio tracks only, no text) | Implemented, tested | js: `speaker-tags.test.js`, `voice-separation.test.js`; dj: `test_ica.py` |
| Speaker grouping from one microphone (Experimental, opt-in, needs `scripts/get_speaker_models.py`): the page records locally, groups voices on the device, the coach names each group; no audio or voice data is uploaded or kept | Implemented; tested on synthetic voices only, not yet on real people | js: `speaker-groups.test.js`; py: `test_speaker_tags.py`; e2e: `speaker-grouping.spec.js` (with `SPEAKER_WAV`) |
| Recap of a note | Implemented, tested | dj: `test_ai.py::test_recap_ask_answers_and_the_streamed_brief_on_django` |

## Players

| Feature | Status | Evidence |
|---|---|---|
| Roster: add, edit, mark inactive, copy to next season | Implemented, tested, browser-tested | dj: `test_roster.py`; e2e: `roster › adds a player` |
| Player page: timeline, assignments, film, development | Implemented, tested | js: `player-directory.test.js` |
| Meeting preparation brief (streamed) | Implemented, tested | dj: `test_streamed_preparation_brief_streams_through_django`; legacy: `test_preparation.py` |
| Skill checks as written observations (no 1–5 scores; older numbers are kept in the database but not shown) and "Who played?" game lists | Implemented, tested, browser-tested (`no-grades.spec.js`) | dj: `test_film.py::test_drawings_skill_checks_and_packs`, `test_schedule.py::test_official_games_only_and_nothing_without_a_list` |
| Red/amber/green player status from code | Implemented, tested | js: `coach-dashboard.test.js`. Not a rating of the player: it shows only whether homework is open or late |

## Schedule

| Feature | Status | Evidence |
|---|---|---|
| Day, week, month and year views; add, edit and delete events; weekly repeats | Implemented, tested, browser-tested | dj: `test_events_crud_and_repeat_weekly_expansion`; js: `schedule-ux.test.js`; e2e: `schedule › shows in the player calendar` |
| Export to .ics | Implemented, tested | dj: `test_ics_export_route_and_coach_todos_stay_in_the_app` |
| Player calendar shows team events only | Implemented, tested, browser-tested | dj: `test_played_and_development_routes_and_players_cannot_see_the_coach_schedule`; e2e: `schedule` |
| Google or Outlook calendar sync | Planned | — |

## Film and strategy

| Feature | Status | Evidence |
|---|---|---|
| Film: video upload (streamed, range playback) or YouTube/Vimeo/Hudl/Drive link | Implemented, tested | dj: `test_video_upload_is_streamed_and_played_back_with_ranges`, `test_links_clips_notes_grades_playlists_and_summaries` |
| Notes at a time, clips, Play checks (✓ did the assignment / ✗ missed it, with what happened; no percentages, targets or grades), summaries, cut-ups and teach lists | Implemented, tested, browser-tested (`no-grades.spec.js`) | dj: `test_links_clips_notes_grades_playlists_and_summaries`; js: `film-room.test.js` |
| Film packs (read-only link for a player, expires after 14 days) | Implemented, tested | dj: `test_drawings_skill_checks_and_packs` |
| Share film and strategy boards with players | Implemented, tested, browser-tested | dj: `test_coach_only_and_shared_stream`, `test_only_shared_boards_reach_players`; e2e: `film and strategy sharing` |
| Strategy boards and playboard drawing | Implemented, tested | dj: `test_boards.py`; js: `playboard.test.js`; legacy: `test_strategy.py` |

## Chat and calls

| Feature | Status | Evidence |
|---|---|---|
| 1-on-1 and group chat, live over WebSocket; members only | Implemented, tested, browser-tested | dj: `test_chat.py::test_only_members_list_read_send_or_listen_coach_included`; e2e: `chat › messages a player, who sees it` |
| Groups: rename, add, leave; delete, block, report | Implemented, tested | dj: `test_groups_rename_add_leave_and_new_members_do_not_see_old_history`, `test_delete_block_and_report` |
| Voice and video calls (WebRTC, peer to peer), marked experimental | Implemented, tested (signalling only; a real call between two devices not yet tried) | dj: `test_calls_ring_decline_accept_signal_hang_up_and_members_only`. Calls across the internet need a TURN relay (planned); off in the online demo |

## Ask Aivana and AI controls

| Feature | Status | Evidence |
|---|---|---|
| Ask Aivana side panel: answers from saved records, with sources | Implemented, tested, browser-tested | dj: `test_eval_39.py` (39 synthetic cases), `test_recap_ask_answers_and_the_streamed_brief_on_django`; e2e: `Ask Aivana answers from saved records` |
| Private mode: no AI call at all; on by default | Implemented, tested, browser-tested | dj: `test_private_mode_means_no_ai_call_and_live_payloads_are_pseudonymized`, `test_private_mode_is_forced_on_in_the_demo_even_if_the_setting_says_off`; e2e: `settings › Private mode and keeping health sentences local are on by default` |
| Names replaced with codes before anything is sent to Aivana | Implemented, tested | dj: `test_private_mode_means_no_ai_call_and_live_payloads_are_pseudonymized`; legacy: `test_security.py` |
| Health and insurance records never sent to Ask or preparation | Implemented, tested | dj: `test_ask_never_reads_records_with_a_sensitive_topic_even_without_the_flag`; legacy: `test_preparation.py` |
| Health and insurance sentences kept on the server before extraction (Settings → Privacy, on by default) | Implemented, tested, browser-tested | dj: `test_privacy_controls.py::test_extraction_never_sends_health_sentences_when_on`; e2e: `settings` |
| Unapproved drafts deleted after a set number of days (off by default) | Implemented, tested, browser-tested | dj: `test_privacy_controls.py::test_old_unapproved_drafts_are_deleted_only_when_the_coach_sets_days`; e2e: `settings` |
| Every route checked for visitors, players and the coach; isolation between players | Implemented, tested | dj: `test_security_suite.py` (reads the route list from Django) |
| AI usage card and monthly token budget (notices at 80 and 95%, stop at 100%) | Implemented, tested | dj: `test_ai_usage.py`, `test_budget_at_100_percent_stops_calls_before_anything_is_sent_and_header_notices_at_80_and_95` |
| Out of tokens, busy, key or service problems: friendly message, notes kept, other features keep working | Implemented, tested | dj: `test_each_aivana_error_becomes_a_friendly_ai_off_answer`, `test_other_features_keep_working_while_ai_is_off`; js: `ai-status.test.js`. Checked by hand 2026-12-13 (desktop and 390 px) |
| Team-level Ask Aivana (questions across players) | Planned | — |

## Player portal

| Feature | Status | Evidence |
|---|---|---|
| Home, homework, calendar, private notes, shared film and boards, chat, settings | Implemented, tested, browser-tested | dj: `test_routing.py::test_players_are_kept_to_their_own_pages`; js: `player-app.test.js`; e2e: `player-access › writes a private note`, `phone-layout › player pages` |
| Health page | Planned (not in the menu) | — |

## Layout and the online demo

| Feature | Status | Evidence |
|---|---|---|
| Accessibility: no WCAG 2.1 A/AA problems found by axe-core on the sign-in page, every coach view and every player page | Implemented, browser-tested | e2e: `accessibility.spec.js` (fails on serious or critical; on 2026-12-14 none of any level). Not tested with a screen reader |
| Phone layout: no page scrolls sideways at 390 px | Implemented, browser-tested | e2e: `phone-layout.spec.js` (every coach and player page). Checked by hand 2026-12-13 at 360, 390 and 768 px |
| Online demo (`DEMO_MODE=1`): made-up data reset nightly, no uploads, no deleting, no sign-ups, Private mode forced on, calls off | Implemented, tested | dj: `test_demo.py`. Checked by hand 2026-12-13 on a local demo-mode server |
| Online demo: AI features show prepared examples or code-made results, labelled "Prepared results · no live AI"; no live AI or tokens | Implemented, tested | js: `demo-mode.test.js`; dj: `test_demo.py`, `test_ai_hard_limits.py` |
| Online demo: a private copy per visitor, "Reset my demo", copies capped (40) and deleted after 2 hours unused; chat polls instead of a WebSocket | Implemented, tested (locally; not yet deployed) | dj: `test_demo_sandboxes.py`; js: `demo-mode.test.js`. Checked 2026-12-15 in Edge with two visitors on a local demo-mode server |

## Planned (not built)

These are in `docs/roadmap.md`, in priority order:
1. Speaker grouping from one microphone: test with consenting volunteers (docs/volunteer-voice-test.md); a "fewer / more speakers" control if real voices need it
2. A needs-a-follow-up dashboard
3. Stop homework from also appearing as feedback (the main cause of the confidence miscalibration)
4. Fixed categories plus free tags
5. Faster review
6. Team-level Ask Aivana
7. Calls through a TURN relay
8. Multi-team installs
9. Calendar sync
10. The player Health page (taken out of the menu)
11. Text from the two-microphone voice split
