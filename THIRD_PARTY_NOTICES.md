# Third-party notices

Falcon Follow-up uses these third-party components. They keep their own owners and licences.

## Shipped to visitors' browsers (online demo, speaker grouping)

The Docker build downloads these from their original sources, checks their SHA-256 sums (`scripts/get_speaker_models.py`)
and serves them with a credits file at `/speaker-models/NOTICE.txt`.

- **ONNX Runtime Web 1.22.0**, MIT licence, (c) Microsoft Corporation. https://github.com/microsoft/onnxruntime
- **Silero VAD (v4)**, MIT licence, (c) Silero Team. https://github.com/snakers4/silero-vad
- **CAM++ speaker-embedding model trained on VoxCeleb**, from WeSpeaker (https://github.com/wenet-e2e/wespeaker),
  ONNX export distributed by k2-fsa/sherpa-onnx. WeSpeaker's VoxCeleb models follow the dataset's licence,
  [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). Changed by this
  project: converted to 8-bit weights (int8).
  - H. Wang et al., "WeSpeaker: A research and production oriented speaker embedding learning toolkit", ICASSP 2023.
  - H. Wang et al., "CAM++: A Fast and Efficient Network for Speaker Verification Using Context-Aware Masking",
    INTERSPEECH 2023.
  - VoxCeleb: J. S. Chung, A. Nagrani, A. Zisserman, "VoxCeleb2: Deep Speaker Recognition", INTERSPEECH 2018;
    A. Nagrani, J. S. Chung, A. Zisserman, "VoxCeleb: a large-scale speaker identification dataset", INTERSPEECH 2017.
    https://www.robots.ox.ac.uk/~vgg/data/voxceleb/

## Server and build

- Python packages in `backend_django/requirements.txt` and `requirements-postgres.txt` (Django, Django REST framework,
  Channels, Daphne, WhiteNoise and others) under their own licences, all permissive; psycopg (LGPL) is only used
  with PostgreSQL.
- Development tools in `frontend/package.json` (Vite, Sass, Playwright, axe-core and others) under their own licences.
  The built page includes no third-party runtime library.

## Not the team's work

- `frontend/public/assets/bgsu-falcon.png`: Bowling Green State University's athletics mark (a BGSU trademark), used in
  the local hackathon build only; the online demo leaves it out.
- `frontend/public/assets/login-stadium-photo.jpg`: source not recorded; the online demo leaves it out.
- Aivana is a third-party AI service; its name belongs to its owner.
