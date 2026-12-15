# Speaker grouping from one microphone: prototype evaluation

Date: 2026-12-14. **Status: evaluated as a separate prototype; not part of the app yet.** The prototype code, test
audio, downloaded models and raw results are kept outside this repository; the file names below refer to that folder.

## The short answer

- **It works in the browser, on this machine, on synthetic voices.** On a held-out test set of 11 synthetic
  conversations, the browser version groups speakers with a **5.3% diarization error rate** (DER), and finds the
  **right number of speakers in 11 of 11** recordings. I measured this in Edge 158 and Chrome 159.
- **It runs in the page.** No audio or voice data leaves the browser. The speaker embeddings live only in memory
  while it runs and are dropped afterwards, so no voiceprints are stored.
- **Visitors install nothing.** It is plain JavaScript plus onnxruntime-web and two model files, about 20 MB on the
  first visit (the browser can cache them). It needs no special server headers.
- **Speed:** about **0.06 × real time** on this PC, so a 5-minute meeting takes about 20 s. With the CPU slowed 4×
  in Edge DevTools (an emulation, not a real phone) it took about 2 minutes.
- **Not yet tested:** real human voices, real phones, Firefox and Safari, and how well the groups line up with
  transcript lines in the app.

## What was tested

### The test set (synthetic, made here)

Three Windows voices read made-up coaching lines: Microsoft David (male), Zira (female) and Mark (male, OneCore).
The script lives in `tools/make_set.py`. The clips are mixed into 11 scenarios with exact ground truth (RTTM). I
built two copies with different random seeds: `set` (used for tuning) and `set_heldout` (used only to check).

| Scenario | What it tests |
|---|---|
| A two_clean | 2 speakers (male, female), clean turn-taking |
| B three_clean | 3 speakers, including 2 male voices |
| C quick_backchannel | 3 speakers, 0.05–0.4 s gaps, many "Yeah." / "Okay." |
| D interruptions | 40% of turns start 0.2–0.6 s before the other person ends |
| E heavy_overlap | 60% of turns overlap by 0.6–1.5 s |
| F / G noise | background noise plus far-away mumbling at 15 dB and 5 dB SNR |
| H room_echo_noise | room echo (0.45 s) plus noise at 10 dB |
| I one_speaker | one voice only (it must not invent a second person) |
| J two_men | David and Mark only |
| K long_meeting | 4.9 minutes, 120 turns, echo, noise, overlap, backchannels |

The scorer (`tools/der.py`, my own) works on 10 ms frames, counts overlapping speech, leaves out a 0.25 s collar
around boundaries (the usual NIST setup), and maps groups to speakers with the Hungarian algorithm.

### Two pipelines compared

1. **sherpa-onnx's built-in diarization.** pyannote segmentation 3.0 plus an embedding model plus fast clustering.
   It is available as a ready-made browser build (v1.13.7, 46 MB), so no Emscripten toolchain was needed.
2. **A simpler pipeline I wrote.** Silero VAD finds speech, which is cut into 1.5 s windows (0.75 s hop). CAM++
   computes a speaker embedding per window. Average-linkage clustering with cosine threshold 0.45 follows. Groups
   with less than 6% of the speech (or under 2 s) are folded into the nearest group. Finally there is a 10 ms vote
   and smoothing.

### Results, native (Python, one thread)

Held-out set, mean DER over 11 scenarios:

| Pipeline | Embedding model | Mean DER | Right speaker count |
|---|---|---|---|
| Built-in, threshold 0.6 | CAM++ (English) | 25.2% | 9/11 |
| Built-in, told the true number of speakers | CAM++ | 22.6% | 11/11 |
| **Windows + clustering** | **CAM++** | **5.3%** | **11/11** |
| Windows + clustering | TitaNet-small | 5.9% | 11/11 |

The built-in pipeline mostly merged the two male voices. On scenario B, David and Mark landed in one group, even
though the same models separate them easily on clean clips: cosine similarity is about 0.85 for the same voice and
about 0.30–0.40 for David against Mark. The loss happens in the pipeline's short-window segmentation, not in the
voices themselves.

### Results, browser (the actual JavaScript)

`web/app/speaker-groups.js` uses onnxruntime-web 1.22 (WASM, 1 thread) and my own Kaldi-style fbank. It matches
sherpa-onnx's features at cosine 0.98–0.995.

| Browser | Set | Mean DER | Right count | Mean RTF | Difference from Python reference |
|---|---|---|---|---|---|
| Edge 158, CAM++ fp32 (29 MB) | tuning | 6.0% | 11/11 | 0.058 | 0.00% |
| Edge 158, CAM++ fp32 | held-out | 5.4% | 11/11 | 0.058 | 0.00% |
| Chrome 159, CAM++ fp32 | tuning | 6.0% | 11/11 | 0.057 | 0.00% |
| Chrome 159, CAM++ fp32 | held-out | 5.4% | 11/11 | 0.058 | 0.00% |
| **Edge 158, CAM++ int8 (8.4 MB)** | tuning | 5.7% | 11/11 | 0.060 | ≤3.1% |
| **Edge 158, CAM++ int8** | held-out | **5.3%** | **11/11** | 0.062 | ≤1.0% |

Per scenario (Edge, fp32, held-out set), DER:

| A | B | C | D | E | F | G | H | I | J | K |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.0% | 0.0% | 2.7% | 1.7% | 11.4% | 9.2% | 10.5% | 10.4% | 0.1% | 3.7% | 9.5% |

- **Overlap** (E) is the weakest case. The pipeline gives one speaker per moment, so the second voice in an overlap
  counts as missed speech.
- **Noise and echo** (F, G, H, K) add about 9–10%, mostly from background mumbling being taken as speech.
- **Clean turn-taking, interruptions and backchannels** (A–D, I, J) are at 0–4%.

### Speed, memory, sizes

| Measure | Value |
|---|---|
| 5-minute meeting, Edge, this PC (16 threads available, 1 used) | 20 s (RTF 0.069) |
| Same, Edge with 4× CPU throttling (emulation) | 116 s (RTF 0.40) |
| Model load and compile, local server | 0.6 s (fp32), 1.1 s (int8); 5.9 s with 4× throttling |
| Browser memory added over an idle page (whole process tree, peak) | about 330 MB (Edge), about 400 MB (Chrome) |
| JS heap at the end | 23–24 MB |
| Download: onnxruntime-web runtime | 11.2 MB (wasm) + 70 KB (JS) |
| Download: Silero VAD | 0.64 MB |
| Download: CAM++ int8 / fp32 | 8.4 MB / 29.3 MB |
| **Total first visit (int8)** | **about 20 MB** |
| For comparison, the sherpa-onnx prebuilt diarization bundle | 57.7 MB |

### Licences

| Part | Licence | How checked |
|---|---|---|
| onnxruntime-web 1.22.0 | MIT | its package.json |
| sherpa-onnx (only used for comparison, not needed in the final pipeline) | Apache-2.0 | pip metadata, project docs |
| pyannote segmentation 3.0 (built-in pipeline only, not needed) | MIT (CNRS) | LICENSE file in the download |
| CAM++ (WeSpeaker, VoxCeleb) | Hugging Face tag: Apache-2.0. WeSpeaker docs: follows VoxCeleb, CC BY 4.0. VoxCeleb (KAIST page): CC BY 4.0 **"for research purposes"**; Oxford pages: CC BY-SA 4.0 for metadata | Web pages, 2026-12-15. Re-checked the same day: WeSpeaker's pretrained-model page says its VoxCeleb models follow CC BY 4.0; the VoxCeleb licence text (mm.kaist.ac.kr/datasets/voxceleb/files/license.txt) is CC BY 4.0 with no research-only or non-commercial clause; the KAIST page's "for research purposes" wording and the apache-2.0 tag are the only differences. Used under CC BY 4.0 with attribution, the stricter reading |
| TitaNet-small (NVIDIA) | **not confirmed** (its page returned 401) | not used |
| 3D-Speaker ERes2Net (inside the sherpa bundle) | code Apache-2.0; weights **not confirmed** | not used |
| Silero VAD v4 | MIT (silero-vad LICENSE file; keep the notice) | Read 2026-12-15. The README badge's alt text says CC BY-NC, but the badge itself and the LICENSE file say MIT |

Credits shipped with the models (`/speaker-models/NOTICE.txt`, linked from the Voice tab): ONNX Runtime Web (MIT),
Silero VAD (MIT), and CAM++ from WeSpeaker under CC BY 4.0 with the int8 change noted, citing the WeSpeaker and CAM++
papers and the two VoxCeleb papers the licence text asks for.

## What this means for the app

### How it fits (built 2026-12-15, Experimental)

The Voice tab uses the browser's speech recognition. Chrome sends that audio to Google, and Edge sends it to
Microsoft; the app already says so. That gives text and a time per line, but **no audio**. With grouping turned on
(and consent ticked for that recording), the page also records the microphone itself (`voice-recorder.js`, an
AudioWorklet at 16 kHz). That recording never leaves the page.

When the coach stops:
1. The models load once, with a progress bar (`speaker-worker.js`, a Web Worker, so the page stays responsive).
2. The groups are computed (`speaker-groups.js`: the same steps as `pipeline_ref.py`; its features are checked
   against the Python reference in `speaker-groups.test.js`).
3. Each transcript line gets the group that overlaps it most (`alignLines`). Lines are kept one per dictated piece,
   with a start and end time.
4. The coach sees "Speaker 1, Speaker 2, …", names each group once from the speaker list, and can still change any
   single line. A line the coach tapped by hand keeps the coach's tag.

If anything fails (no models, no microphone, too short, the coach skips), the lines stay and can be tagged by hand.

**Browser check (Edge, fake microphone playing held-out synthetic meetings, real models, stand-in speech-to-text):**
three clean voices 30/30 lines right, three voices with interruptions 25–26/30 (varies between runs), two similar men's voices 22/24; the
right number of groups each time; no request left the site; saved lines carry no voice data.

### Not yet done or tested

- **Real people.** Synthetic voices are cleaner and more consistent than people. Accuracy on real coaches and players
  in a real room is unknown. Next: the volunteer test in [volunteer-voice-test.md](volunteer-voice-test.md).
- **Real dictation timing.** The browser check replaced speech-to-text with exact times. Real Web Speech results
  arrive a little late, so lines near a speaker change may land in the wrong group. Not yet measured.
- **Phones, Firefox and Safari:** not tested (Firefox is not installed here, and there is no phone). The option is
  hidden where the browser lacks the needed audio features.
- **Overlapping speech** keeps only one speaker per moment.
- **Settings** (threshold 0.45, 6% minimum share) were tuned on synthetic voices. On real voices they may need a
  "fewer / more speakers" control.
- **Licence:** CAM++ is used under CC BY 4.0 with attribution (see Licences above); the project owner decided on
  2026-12-15 to include it in the online demo after that check. The models are not committed to the
  repository: the Docker build downloads them from their original sources and checks their SHA-256 sums.

## Files

- `tools/make_set.py`, `tools/speak.ps1`: make the synthetic test set.
- `tools/der.py`: scorer.
- `tools/run_native.py`: sherpa built-in pipeline.
- `tools/run_windows.py`: my pipeline, using sherpa parts.
- `tools/pipeline_ref.py`: my pipeline in numpy + onnxruntime, the reference for the browser.
- `tools/fbank_check.py`, `tools/fbank_variants.py`: feature matching.
- `tools/voice_similarity.py`, `tools/confusion.py`: diagnosis.
- `web/app/speaker-groups.js`: the browser version.
- `web/app/bench.html`, `tools/bench_browser.mjs`, `tools/measure.py`, `tools/score_browser.py`: browser bench.
- `results*/`: raw JSON for every run in this report.
- `downloads/`, `models/`: downloaded builds and models, plus the int8 model I made.
