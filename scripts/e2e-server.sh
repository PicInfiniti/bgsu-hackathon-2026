#!/usr/bin/env bash
# Starts a throw-away Django server for the browser tests (frontend/e2e): fresh SQLite database with the synthetic
# demo accounts and practice meetings, the built page from frontend/dist, no Aivana key, a random encryption key.
# Usage: scripts/e2e-server.sh [port] [python]   (run from the repository root after: cd frontend && npm run build)
set -euo pipefail
PORT="${1:-8020}"
PY="${2:-python}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
if command -v cygpath >/dev/null; then WORK="$(cygpath -m "$WORK")"; ROOT="$(cygpath -m "$ROOT")"; fi   # Git Bash on Windows
export DJANGO_SECRET_KEY="e2e-only-$RANDOM$RANDOM"
export DATABASE_URL="sqlite:///$WORK/e2e.sqlite3"
export COACH_FILM_DIR="$WORK/film" NOTE_FILES_DIR="$WORK/note-files"
export COACH_ENV_FILE="$WORK/no.env"          # never reads backend/.env, so no real key is used
export FRONTEND_DIST="$ROOT/frontend/dist"
export CSRF_TRUSTED_ORIGINS="http://127.0.0.1:$PORT"
export DATA_ENCRYPTION_KEY="$("$PY" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
echo "Throw-away database and files: $WORK (delete this folder when you are done)"
cd "$ROOT/backend_django"
"$PY" manage.py migrate --noinput -v0
exec "$PY" -m daphne -b 127.0.0.1 -p "$PORT" falcon.asgi:application
