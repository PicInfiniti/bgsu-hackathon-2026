# Installation

This sets up the Django version of Falcon Follow-up on one computer, with made-up demo data.
The original hackathon build (FastAPI) is described at the end.

| | Status |
|---|---|
| Windows 11, PowerShell | **Tested** on 2026-12-13: a fresh clone, following only this page |
| macOS and Linux | Steps given, **not yet tested** |

## Ports

| What | Address |
|---|---|
| Django backend (API, chat WebSocket, admin) | http://127.0.0.1:8002 |
| Page during development (Vite, forwards `/api` to 8002) | http://127.0.0.1:5175 |
| Original FastAPI build (`main` branch only) | API 8001, page 5174 |

## You need

- Git
- Python 3.12 or newer
- Node.js 22 or newer

No Aivana key is needed to try the app. Without one, AI features use the code-only fallbacks, and **Private mode** is on by default.

## Windows (PowerShell), tested

```powershell
git clone https://github.com/PicInfiniti/bgsu-hackathon-2026.git falcon-follow-up
cd falcon-follow-up
git checkout public-demo
```

Backend: create a virtual environment and install the packages.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend_django\requirements.txt
```

Settings: copy the example file and fill in a Django secret key and an encryption key.

```powershell
Copy-Item backend\.env.example backend\.env
$secret = .venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
$dataKey = .venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
(Get-Content backend\.env) -replace '^DJANGO_SECRET_KEY=$', "DJANGO_SECRET_KEY=$secret" -replace '^DATA_ENCRYPTION_KEY=$', "DATA_ENCRYPTION_KEY=$dataKey" | Set-Content backend\.env
```

Keep `backend/.env` private. It is in `.gitignore`. Back up the encryption key: without it, the stored data can't be read.

Database: this creates `backend_django/falcon.sqlite3` with the demo accounts and the made-up practice meetings.

```powershell
cd backend_django
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8002
```

Leave that window open. Then, in a **second** PowerShell window, from the repository folder:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5175/login and sign in with a demo account (below).

## macOS and Linux (not yet tested)

```bash
git clone https://github.com/PicInfiniti/bgsu-hackathon-2026.git falcon-follow-up
cd falcon-follow-up
git checkout public-demo
python3 -m venv .venv
.venv/bin/python -m pip install -r backend_django/requirements.txt
cp backend/.env.example backend/.env
secret=$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(50))")
data_key=$(.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
sed -i.bak -e "s|^DJANGO_SECRET_KEY=$|DJANGO_SECRET_KEY=$secret|" -e "s|^DATA_ENCRYPTION_KEY=$|DATA_ENCRYPTION_KEY=$data_key|" backend/.env
cd backend_django
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py runserver 127.0.0.1:8002
# second terminal, from the repository folder:
cd frontend && npm ci && npm run dev
```

## Demo accounts (made-up people)

| Role | Email | Password |
|---|---|---|
| Coach | `coach.demo@bgsu.edu` | `Falcons-Demo-2026` |
| Player (Jordan Ellis) | `jordan.demo@bgsu.edu` | `Falcons-Demo-2026` |
| Player (Taylor Hayes) | `taylor.demo@bgsu.edu` | `Falcons-Demo-2026` |

These accounts exist only on a local install, for trying the app. The password is public. Don't use them for real data. The online demo creates its own accounts with random passwords instead.

To sign in with `demo` / `demo`, add `DEMO_LOGIN=1` to `backend/.env` and restart the backend.

## Optional

- **Aivana:** put your key in `AIVANA_API_KEY` in `backend/.env` and restart the backend. Then turn Private mode off in Settings → Privacy. The key stays on the server, and the browser never calls Aivana.
- **One server instead of two:** run `npm run build` in `frontend/`, **restart the backend** (it finds the built files when it starts), then open http://127.0.0.1:8002. Django serves the built page itself.
- **Video conversion:** converting avi, mkv or wmv film to MP4 needs `ffmpeg` on the PATH.

## Run the tests

```powershell
cd backend_django; ..\.venv\Scripts\python.exe -m pytest -q; cd ..
cd frontend; npm test; npm run build; cd ..
```

The browser tests are in [testing.md](testing.md).

## Troubleshooting

| Message | Fix |
|---|---|
| `Set DJANGO_SECRET_KEY in backend/.env` | Run the settings step above. |
| `Port 5175 is in use` | Another Vite is running. Close it, or stop the process using port 5175. |
| `DATA_ENCRYPTION_KEY does not match the stored data` | The database was made with another key. Put the old key back, or start fresh by deleting `backend_django/falcon.sqlite3` (that deletes its data) and running `migrate` again. |
| The page loads, but sign-in says the server can't be reached | The backend window isn't running, or it isn't on 127.0.0.1:8002. |

## The original FastAPI build

The hackathon submission is on the `main` branch: FastAPI on port 8001, the page on 5174. See the README on that branch.
On `public-demo`, Django never runs the FastAPI app. It only reuses helper modules from `backend/`. The `tests/` folder checks those helpers.
