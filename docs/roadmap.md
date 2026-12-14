# Roadmap

[Back to README](../README.md)

The current focus is consolidation: making what exists reliable, tested and documented before adding more.
Items are in priority order. Nothing here is built yet unless it says so.

| # | Item | Why | Size |
|---|---|---|---|
| 1 | **Needs-a-follow-up dashboard**: one list of homework that is late, due soon, or was never discussed again | The core promise of the app is follow-up; today it is spread across the board and player pages | Medium |
| 2 | **Stop homework from also appearing as feedback** | The main source of wrong extra records (most of the 39 extras of 119) and of the poor confidence labels | Small to medium |
| 3 | **Fixed categories plus free tags**: a short fixed list for reports, free tags for the coach's own words | Open categories make filtering and counting across a season unreliable | Medium |
| 4 | **Faster review**: keyboard approve and next, approve a whole player's records, remember the last edits | Review is the step coaches repeat after every meeting | Medium |
| 5 | **Team-level Ask Aivana**: questions across players ("who still owes film work?") | Ask works for one player at a time | Medium |
| 6 | **Calls through a TURN relay** | Calls work on one network only; across the internet they need a relay | Small (configuration) plus hosting |
| 7 | Multi-team installs | One team per installation today | Large |
| 8 | Google and Outlook calendar sync | Today: `.ics` export only | Medium |
| 9 | Player Health page | Shown as "soon" in the player app; needs a careful privacy design first | Medium |

## Also considered

- A records table instead of JSON meeting bodies, if installs grow past one team.
- A keyed hash for the email look-up.
- An audit log of who viewed which record.
- Tested PostgreSQL support.
- macOS and Linux install testing.
- Accuracy measured on notes written by coaches outside the team.

## Done recently

See [CHANGELOG.md](../CHANGELOG.md).
