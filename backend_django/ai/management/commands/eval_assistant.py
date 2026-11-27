"""The 39-case Ask Aivana check, run through the Django version (Demo mode: code path, no AI call).

    python manage.py eval_assistant            (uses a throw-away test database; your data is not touched)

Same cases, same checks and same report as scripts/eval_assistant.py; only the server is Django."""
import json
import sys
from types import SimpleNamespace

from django.core.management.base import BaseCommand


def run_cases():
    """Seeds the known synthetic meetings into the current database and asks the 39 questions over HTTP."""
    from django.conf import settings
    from django.test import Client

    sys.path.insert(0, str(settings.REPO_DIR / 'scripts'))
    import eval_assistant as ev
    from meetings import store

    from django.db import connection
    name = str(connection.settings_dict['NAME'])
    if not (connection.settings_dict.get('TEST', {}).get('NAME') == name or 'test' in name or 'memory' in name):
        raise RuntimeError('The check only runs on a throw-away test database.')
    from film.models import Film
    from meetings.models import Meeting
    from notes.models import Note
    from schedule.models import Event
    for model in (Meeting, Event, Note, Film):  # start from the check's own synthetic data only (as the FastAPI check did)
        model.objects.all().delete()
    ev.seed(SimpleNamespace(save=store.save, list=store.all_meetings, complete=store.complete))
    records_text = ' '.join(i['text'] + ' ' + i['quote'] for m in store.all_meetings() for i in m['items'])
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json').status_code == 200
    rows = []
    for case in ev.CASES:
        cat, q, ctx, _ = case
        body = {'message': q, 'mode': 'demo', 'page': 'home', 'context': {'player_id': ev.P[ctx]} if ctx else {}}
        out = c.post('/api/assistant/message', json.dumps(body), content_type='application/json').json()
        fails = ev.check(case, out, records_text)
        rows.append({'category': cat, 'question': q, 'context': ctx, 'passed': not fails, 'fails': fails, 'reply': out.get('reply', '')[:160]})
    for cat, label, ok in ev.extraction_cases():
        rows.append({'category': cat, 'question': label, 'context': None, 'passed': ok, 'fails': [] if ok else ['extraction check failed'], 'reply': ''})
    return rows, ev.report(rows)


class Command(BaseCommand):
    help = 'Run the 39-case Ask Aivana check against the Django version (throw-away database, no AI calls).'

    def handle(self, *args, **options):
        from django.test.utils import get_runner, setup_test_environment, teardown_test_environment
        from django.conf import settings
        setup_test_environment()
        runner = get_runner(settings)(verbosity=0, interactive=False)
        old = runner.setup_databases()
        try:
            from django.core.management import call_command
            call_command('migrate', verbosity=0)
            rows, text = run_cases()
        finally:
            runner.teardown_databases(old)
            teardown_test_environment()
        self.stdout.write(text)
        passed = sum(r['passed'] for r in rows)
        self.stdout.write(f'Django version: {passed} of {len(rows)} cases passed.')
