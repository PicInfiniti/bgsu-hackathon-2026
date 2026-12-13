"""Response times of the same API routes on the Django version and the old FastAPI version.

Usage: python timing.py django|fastapi <scratch-dir> <out.json> [repeats]
Both run in-process (Django test Client / FastAPI TestClient) on a fresh throw-away SQLite database with the
built-in synthetic demo data, signed in as the demo coach, on the same machine. No real data, no AI calls.
"""
import json
import os
import sys
import time
from pathlib import Path

which, scratch, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
repeats = int(sys.argv[4]) if len(sys.argv) > 4 else 200
ROOT = Path(__file__).resolve().parents[2]
scratch.mkdir(parents=True, exist_ok=True)
ROUTES = ['/api/health', '/api/players', '/api/meetings', '/api/notes', '/api/settings', '/api/strategy-boards', '/api/events']
os.environ.update(COACH_ENV_FILE=str(scratch / 'none.env'), COACH_FILM_DIR=str(scratch / f'film-{which}'), NOTE_FILES_DIR=str(scratch / f'nf-{which}'))
sys.path.insert(0, str(ROOT))

if which == 'fastapi':
    db = scratch / 'fastapi.sqlite3'
    db.unlink(missing_ok=True)
    os.environ['COACH_DB_PATH'] = str(db)
    from fastapi.testclient import TestClient
    from backend import main, auth
    client = TestClient(main.app)
    client.__enter__()
    r = client.post('/api/auth/login', json={'email': 'coach.demo@bgsu.edu', 'password': auth.DEMO_PASSWORD, 'role': 'coach'})
    get = lambda path: client.get(path).status_code
else:
    db = scratch / 'django.sqlite3'
    db.unlink(missing_ok=True)
    os.environ.update(DATABASE_URL=f'sqlite:///{db.as_posix()}', DJANGO_SETTINGS_MODULE='falcon.settings', DJANGO_SECRET_KEY='timing-only')
    sys.path.insert(0, str(ROOT / 'backend_django'))
    import django
    django.setup()
    from django.core.management import call_command
    call_command('migrate', verbosity=0)
    from django.conf import settings
    from django.test import Client
    client = Client()
    r = client.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    get = lambda path: client.get(path).status_code
print(which, 'login', r.status_code)
result = {'framework': which, 'repeats': repeats, 'routes': {}}
for path in ROUTES:
    status = get(path)
    if status != 200:
        result['routes'][path] = {'status': status}
        continue
    for _ in range(20):
        get(path)  # warm-up
    times = []
    for _ in range(repeats):
        t = time.perf_counter(); get(path); times.append((time.perf_counter() - t) * 1000)
    result['routes'][path] = {'status': 200, 'ms': times}
    print(which, path, f'{sorted(times)[len(times)//2]:.2f} ms median')
out.write_text(json.dumps(result), encoding='utf-8')
