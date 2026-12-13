"""Ask Aivana request sizes for the 34 check questions in Live mode (throw-away test database; nothing is sent).

Usage (from backend_django): python ../scripts/stats/ask_sizes.py <out.json>
Aivana is replaced by a stub that records the request size and refuses the call, so the input size is exact
(after pseudonymization) and no token is spent. Output size is not known without a real call; the report uses
the request's own max_tokens cap as the upper bound.
"""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend_django'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'falcon.settings')
os.environ.setdefault('DJANGO_SECRET_KEY', 'stats-only-not-secret')
os.environ['COACH_ENV_FILE'] = os.devnull
import django  # noqa: E402
django.setup()
from django.test.utils import get_runner, setup_test_environment  # noqa: E402
from django.conf import settings  # noqa: E402

setup_test_environment()
runner = get_runner(settings)(verbosity=0, interactive=False)
old = runner.setup_databases()
try:
    from django.core.management import call_command
    call_command('migrate', verbosity=0)
    from django.test import Client
    from backend import aivana
    sys.path.insert(0, str(settings.REPO_DIR / 'scripts'))
    import eval_assistant as ev
    from meetings import store
    ev.seed(SimpleNamespace(save=store.save, list=store.all_meetings, complete=store.complete))
    sent = []

    def stub(endpoint, body):
        sent.append({'input_tokens': round(len(json.dumps(body, ensure_ascii=False)) / 4), 'max_tokens': body.get('max_tokens')})
        raise aivana.AivanaError('stub: not sent', 503, kind='unavailable')
    aivana._send = stub
    os.environ['AIVANA_API_KEY'] = 'stub-not-a-key'
    c = Client()
    c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    c.patch('/api/settings', json.dumps({'privacy': {'private_mode': False}}), content_type='application/json')
    rows = []
    for cat, q, ctx, _ in ev.CASES:
        before = len(sent)
        aivana._mark(None)
        c.post('/api/assistant/message', json.dumps({'message': q, 'mode': 'live', 'page': 'home', 'context': {'player_id': ev.P[ctx]} if ctx else {}}), content_type='application/json')
        rows.append({'category': cat, 'calls': sent[before:]})
    Path(sys.argv[1]).write_text(json.dumps({'feature': 'Ask Aivana', 'questions': rows}, indent=1), encoding='utf-8')
    ai = [r for r in rows if r['calls']]
    print(len(rows), 'questions;', len(ai), 'would call Aivana;', 'mean input', round(sum(r['calls'][0]['input_tokens'] for r in ai) / max(1, len(ai))))
finally:
    runner.teardown_databases(old)
