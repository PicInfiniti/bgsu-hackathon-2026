# Roadmap

[Back to README](../README.md)

The current focus is consolidation: making what exists reliable, tested and documented before adding more.
Items are in priority order. Nothing here is built yet unless it says so.

| # | Item | Why | Size |
|---|---|---|---|
| 1 | **Speaker grouping from one microphone** (diarization): group a single-microphone recording by speaker, line the groups up with the transcript, and let the coach name each group by hand. Audio stays on the computer, no identity is guessed and no voiceprints are kept. Prototype evaluated (2026-12-14, synthetic voices only): 5.3% error and the right speaker count in 11 of 11 test conversations in Edge and Chrome, about 20 MB to download, about 20 s for a 5-minute meeting; see [diarization-evaluation.md](diarization-evaluation.md). Built into the Voice tab (2026-12-15, Experimental, local only). Next: test with consenting volunteers ([volunteer-voice-test.md](volunteer-voice-test.md)) and decide the CAM++ licence before public use | Today speaker labels are tapped by hand, and the two-microphone split gives no text | Large (evaluation first) |
| 2 | **Needs-a-follow-up dashboard**: one list of homework that is late, due soon, or was never discussed again | The core promise of the app is follow-up; today it is spread across the board and player pages | Medium |
| 3 | **Stop homework from also appearing as feedback** | The main source of wrong extra records (most of the 39 extras of 119) and of the poor confidence labels | Small to medium |
| 4 | **Fixed categories plus free tags**: a short fixed list for reports, free tags for the coach's own words | Open categories make filtering and counting across a season unreliable | Medium |
| 5 | **Faster review**: keyboard approve and next, approve a whole player's records, remember the last edits | Review is the step coaches repeat after every meeting | Medium |
| 6 | **Team-level Ask Aivana**: questions across players ("who still owes film work?") | Ask works for one player at a time | Medium |
| 7 | **Calls through a TURN relay** | Calls work on one network only; across the internet they need a relay | Small (configuration) plus hosting |
| 8 | Multi-team installs | One team per installation today | Large |
| 9 | Google and Outlook calendar sync | Today: `.ics` export only | Medium |
| 10 | Player Health page | Removed from the player menu until it exists; needs a careful privacy design first | Medium |
| 11 | Text from the two-microphone voice split | The split gives audio tracks only (marked Experimental) | Medium |

## Also considered

- A records table instead of JSON meeting bodies, if installs grow past one team.
- A keyed hash for the email look-up.
- An audit log of who viewed which record.
- Tested PostgreSQL support.
- macOS and Linux install testing.
- Accuracy measured on notes written by coaches outside the team.

## Done recently

See [CHANGELOG.md](../CHANGELOG.md).
