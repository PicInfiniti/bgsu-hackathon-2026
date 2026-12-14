"""When Aivana can't be used: each error type gets a friendly answer and an "AI off" kind, the coach's budget stops calls
before anything is sent (100%), the header shows notices at 80% and 95%, homework falls back to code plus manual entry,
and the key never appears in any answer."""
import io
import json
import urllib.error
from unittest.mock import patch

import pytest
from django.conf import settings
from django.test import Client

from ai.models import AiUsage
from backend import aivana

pytestmark = pytest.mark.django_db(transaction=True)
KEY = 'sk-test-never-shown-123'


def signed_in(who='coach'):
    c = Client()
    c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    return c


def send(c, method, url, body):
    return getattr(c, method)(url, json.dumps(body), content_type='application/json')


def http_error(code, body='', headers=None):
    return urllib.error.HTTPError('https://api.aivana.ai/v1/generate', code, 'error', headers or {}, io.BytesIO(body.encode()))


@pytest.fixture(autouse=True)
def fresh_state():
    aivana._mark(None)
    yield
    aivana._mark(None)


def ask(c):
    return send(c, 'post', '/api/notes/clean-transcript', {'text': 'number two needs to run the slant', 'mode': 'live'})


@pytest.mark.parametrize('error, kind, status', [
    (http_error(402, '{"error":"payment required"}'), 'out_of_tokens', 402),
    (http_error(403, '{"error":{"message":"insufficient credits"}}'), 'out_of_tokens', 402),
    (http_error(429, '{"error":"quota exceeded for this month"}'), 'out_of_tokens', 402),
    (http_error(429, '{"error":"slow down"}', {'Retry-After': '30'}), 'busy', 429),
    (http_error(401), 'key', 401),
    (http_error(403, '{"error":"forbidden"}'), 'key', 403),
    (http_error(500), 'unavailable', 503),
    (http_error(503), 'unavailable', 503),
    (TimeoutError('timed out'), 'unavailable', 504),
    (urllib.error.URLError('no route'), 'unavailable', 504),
])
def test_each_aivana_error_becomes_a_friendly_ai_off_answer(error, kind, status):
    c = signed_in()
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': False}})
    with patch.dict('os.environ', {'AIVANA_API_KEY': KEY}), patch('urllib.request.urlopen', side_effect=error):
        r = ask(c)
    assert r.status_code == status
    data = r.json()
    assert data['ai_off'] == kind and 'Your notes are safe' in data['detail']
    if kind == 'out_of_tokens':
        assert data['detail'].startswith('Aivana is out of tokens for now.')
    if kind == 'busy':
        assert r['Retry-After'] == '30' and data['retry_after'] == 30 and '30 seconds' in data['detail']
    assert KEY not in r.content.decode()
    status_now = c.get('/api/ai/status').json()
    assert status_now['ai_off'] == kind
    assert c.post('/api/ai/status').json()['ai_off'] is None  # Retry: the next AI action tries again
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': True}})


def test_no_key_is_a_key_problem_and_players_get_the_plain_message():
    c = signed_in()
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': False}})
    with patch.dict('os.environ', {'AIVANA_API_KEY': ''}):
        r = ask(c)
    assert r.status_code == 503 and r.json()['ai_off'] == 'key'
    player = signed_in('jordan')
    s = player.get('/api/ai/status').json()
    assert s['ai_off'] == 'key' and s['message'] == "AI help isn't available right now. Your notes are safe."
    assert 'percent_used' not in s  # players never see the coach's budget
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': True}})


def test_budget_at_100_percent_stops_calls_before_anything_is_sent_and_header_notices_at_80_and_95():
    c = signed_in()
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': False}})
    assert send(c, 'patch', '/api/settings', {'ai_budget': {'monthly_tokens': 10000}}).status_code == 200
    coach_id = c.get('/api/auth/me').json()['user']['id'] if c.get('/api/auth/me').status_code == 200 else None
    def used(n):
        AiUsage.objects.all().delete()
        AiUsage.objects.create(feature='Ask Aivana', user_id=coach_id, endpoint='generate', input_tokens=n, output_tokens=0, cached_tokens=0, credits=0, estimated=False)
    used(7900); assert c.get('/api/ai/status').json()['notice'] is None
    used(8000); assert c.get('/api/ai/status').json()['notice'] == 80
    used(9600); s = c.get('/api/ai/status').json(); assert s['notice'] == 95 and s['ai_off'] is None
    used(10000)
    s = c.get('/api/ai/status').json()
    assert s['notice'] == 100 and s['ai_off'] == 'out_of_tokens' and s['reason'] == 'budget'
    with patch.dict('os.environ', {'AIVANA_API_KEY': KEY}), patch('urllib.request.urlopen', side_effect=AssertionError('nothing may be sent')) as sent:
        r = ask(c)
    assert not sent.called
    assert r.status_code == 402 and r.json()['ai_off'] == 'out_of_tokens' and r.json()['reason'] == 'budget'
    assert 'Your notes are safe' in r.json()['detail']
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': True}, 'ai_budget': {'monthly_tokens': None}})


def test_homework_falls_back_to_code_and_manual_entry_when_ai_is_off():
    c = signed_in()
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': False}})
    from backend.core import DEMO
    p = DEMO['players'][0]
    meeting = {'title': 'Check-in', 'date': '2026-11-20', 'meeting_type': 'individual', 'attendees': [p['id']],
               'note': f"Good week overall. {p['name']} needs to watch the red zone film before Friday. Weather looks fine."}
    with patch.dict('os.environ', {'AIVANA_API_KEY': KEY}), patch('urllib.request.urlopen', side_effect=http_error(402)):
        r = send(c, 'post', '/api/extract', {**meeting, 'mode': 'live'})
    assert r.status_code == 200, r.content
    data = r.json()
    assert data['origin'] == 'code' and data['warnings'][0].startswith('Aivana is out of tokens for now.')
    assert len(data['items']) == 1 and data['items'][0]['player_id'] == p['id'] and data['items'][0]['confidence'] == 'low'
    assert 'red zone film' in data['items'][0]['quote']
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': True}})


def test_other_features_keep_working_while_ai_is_off():
    c = signed_in()
    aivana._mark('out_of_tokens')
    assert c.get('/api/notes').status_code == 200
    assert c.get('/api/settings').status_code == 200


def test_private_mode_find_homework_uses_code_only_and_never_calls_aivana():
    c = signed_in()
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': True}})
    from backend.core import DEMO
    p = DEMO['players'][0]
    meeting = {'title': 'Check-in', 'date': '2026-11-20', 'meeting_type': 'individual', 'attendees': [p['id']],
               'note': f"{p['name']} needs to watch the red zone film before Friday."}
    with patch.dict('os.environ', {'AIVANA_API_KEY': KEY}), patch('urllib.request.urlopen') as sent:
        r = send(c, 'post', '/api/extract', {**meeting, 'mode': 'live'})
    assert sent.call_count == 0
    assert r.status_code == 200 and r.json()['origin'] == 'code' and len(r.json()['items']) == 1
