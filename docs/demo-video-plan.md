# Demo video plan (3 to 5 minutes)

Recorded on the online-demo build with made-up data only. No real players, no real notes, no university logo.
Each step names the screenshot it matches in [screenshots/](screenshots/README.md).

Before recording:

- Reset the demo data (`manage.py reset_demo`) so the numbers match the screenshots.
- Use a 1440 x 900 window. Close other tabs and notifications.
- Decide whether to show Live mode. The public demo has AI turned off. To show Aivana, record on a local copy with a key
  set and Private mode turned off, and say on screen which one you are using.

| Time | Screen | What to say (short) |
|---|---|---|
| 0:00 to 0:20 | Sign-in (desktop-01) | The problem: coaches meet players all season and lose track of who was asked to do what. Falcon Follow-up keeps that list. |
| 0:20 to 0:45 | Coach home (desktop-02) | One place for notes, the calendar and the next game. |
| 0:45 to 1:45 | Coach's notebook (desktop-03) | Write a short note naming two players. Press "Find homework". Each draft sits next to the sentence it came from. Point at the "Check this" hint. Edit one draft, remove one, approve. Nothing is saved before Approve. |
| 1:45 to 2:20 | Homework board (desktop-04) | The approved homework appears here, late items first. Group homework shows progress per player. Mark one done. |
| 2:20 to 2:50 | Player app on a phone (phone-01, phone-02) | The player sees only their own homework and calendar. |
| 2:50 to 3:20 | Privacy settings (desktop-10) | Private mode is on by default: no AI calls. Sentences about health or insurance stay on the computer. Old drafts can be deleted automatically. Names are replaced with codes before anything is sent. |
| 3:20 to 3:50 | Film room and strategy board (desktop-07, desktop-08) | Extras around the core: film notes and play diagrams. Keep this short. |
| 3:50 to 4:20 | Back to the coach home | What is planned next (from docs/roadmap.md), and how it was tested: automated tests, browser tests and an accessibility check. |

Things not to claim in the video:

- Do not say the AI is always right. Say the coach checks every draft.
- Do not say the voice split works on live dictation. It works only on recorded multi-microphone WAV files.
- Do not show or describe any player as rated, ranked or graded. The app does not do that.

A rough screen capture can be kept outside the repository (for example in a `demo-video` folder next to it). Video files
are not committed.
