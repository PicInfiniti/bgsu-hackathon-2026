# Volunteer test: speaker grouping with real voices

Speaker grouping in the Voice tab has only been measured on synthetic voices
([diarization-evaluation.md](diarization-evaluation.md)). This is a short, consented test with real people to find
out how well it works in a real room. It takes about 20 minutes per session. Nothing here is automated: the person
running the test recruits the volunteers and runs each session.

## Ground rules

- **Adults (18+) only**, who agree in writing beforehand. No players' parents' consent is relied on; minors don't take part.
- **No real names in the app.** Use "Volunteer A", "Volunteer B", "Volunteer C". The scripted lines are about made-up
  plays and made-up players.
- **Run it on a local copy with a throw-away database**, not on the online demo and not on a database with real data:
  `scripts/e2e-server.sh 8020 .venv/Scripts/python.exe` starts one in a temporary folder, whose path it prints.
- **Audio, honestly:** the app keeps no audio. The speaker-grouping recording stays in the page's memory and is thrown
  away when grouping ends. But the Voice tab's **speech-to-text is the browser's own service: Chrome sends the audio
  to Google and Edge sends it to Microsoft**. Volunteers must agree to that too, or the session is not run.
- **No other recording.** Don't record the session with a phone or another app. The only things kept are the
  text lines (with "Volunteer A/B/C" labels) and the scores, and they can be deleted on request.
- Anyone can stop at any time, and their lines are then deleted.

## Consent form (print one per volunteer)

> **Falcon Follow-up: speaker grouping test**
>
> I agree to take part in a short test of a feature that tells voices apart in a recorded conversation.
>
> - I am 18 or older.
> - I will read a short made-up script and talk freely for a few minutes about a made-up topic.
> - My speech will be turned into text by the web browser's speech service (Google for Chrome, Microsoft for Edge).
>   This means my voice is sent to that company for the duration of the session.
> - The Falcon Follow-up app compares voices on this computer only. It does not upload or keep any recording or any
>   voice data. Only the text of what was said is kept, labelled "Volunteer A/B/C", never my name.
> - The text and the scores may be summarised in the project's documentation. My name will not appear.
> - I can stop at any time, and I can ask for my lines to be deleted at any time.
>
> Volunteer label: ________  Name: ______________________  Signature: ______________  Date: __________
>
> Session run by: ______________________

Keep the signed forms on paper (or as a scan) outside the repository. **Never commit them.**

## Before the session

1. On the computer you will use: `python scripts/get_speaker_models.py`, then `cd frontend` and `npm run build`.
2. Start a throw-away server: `scripts/e2e-server.sh 8020 .venv/Scripts/python.exe` (Git Bash).
3. Open `http://127.0.0.1:8020` in Chrome or Edge, sign in with the demo coach account, open Notes.
4. Put the laptop in the middle of a table, in an ordinary room. Note the room (quiet office, noisy hallway, …).

## The session (one recording per part)

For each part: in the Voice tab tick **Group speakers automatically**, tick **Everyone being recorded has agreed
to it**, press **Start talking**, run the part, press **Stop**. When the groups appear, **don't name them**: press
**Use this transcript**, give the note a title like `Session 1 part 2`, and save it.

**Part 1: clean turns (2 people, about 2 min).** A and B take turns reading, one line each, waiting for the other
to finish:

- A: "Let's look at the third down from Saturday."
- B: "I lined up too wide and the safety rotated late."
- A: "What did you see before the snap?"
- B: "Two high, then he crept down when the motion went across."
- A: "Good. Next time check the boundary corner first."
- B: "Got it, boundary corner, then the safety."
- A: "Run the dig at twelve yards in practice on Tuesday."
- B: "Twelve yards, Tuesday. Should I watch the clip again?"
- A: "Yes, watch it twice before Tuesday's walkthrough."
- B: "Okay, I'll watch it tonight."

**Part 2: three people (about 3 min).** Add C. Repeat Part 1, with C answering every other question instead of B,
then talk freely for one minute about a made-up game plan.

**Part 3: natural conversation (about 3 min).** A, B and C discuss "what should practice look like next week?"
Short answers and "yeah", "okay" are fine.

**Part 4: interruptions and overlap (about 2 min).** Same topic, but B and C deliberately start speaking before the
other finishes, a few times.

**Part 5: noise (about 2 min).** Repeat Part 1 with a fan, music at low volume, or in a hallway.

## Scoring

The app does not keep audio, so the truth comes from the people in the room, right after each part:

1. Open the saved note, copy its text into `grouped.txt` (lines look like `[00:07] Speaker 2: …`).
2. Copy that file to `truth.txt` and, together with the volunteers, replace each `Speaker N` with who really said the
   line (`Volunteer A`, `Volunteer B`, …). Change nothing else. For scripted parts the script says who spoke.
3. Run `python scripts/score_voice_groups.py grouped.txt truth.txt`. It prints the number of groups against the
   number of people, and the share of lines in the right group.

Keep `grouped.txt` and `truth.txt` outside the repository (they hold what people said). Write down per part: number
of people, room, browser, groups found, lines right, lines left Unknown, and anything odd (for example, the
speech-to-text missing words). Only these numbers go into the docs.

## What would count as good enough

There is no fixed bar yet. As a starting point: the right number of groups in clean parts, and at least 85% of lines
in the right group, which is what the synthetic tests gave (see the browser check in
[testing.md](testing.md)). Results well below that mean the option should stay Experimental or the settings
(threshold 0.45) need a "fewer / more speakers" control.

## After the session

- Stop the server, delete the temporary folder it printed (the throw-away database), and delete the two text files
  once the numbers are written down.
- If a volunteer asks for their lines to be deleted, delete the notes and files; the scores can stay because they
  contain no words.
