"""AI features on Django (ported from tests/test_notebook.py, tests/test_security.py and tests/test_assistant*.py):
photo-to-text and clean-up, Private mode (no AI at all), pseudonymized payloads, Ask Aivana, recap, and the streamed brief."""
import json
from unittest.mock import patch

import pytest
from django.conf import settings
from django.test import Client

from tests.test_meetings_notes import PNG

pytestmark = pytest.mark.django_db(transaction=True)


def coach():
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json').status_code == 200
    return c


def post(c, url, body):
    return c.post(url, json.dumps(body), content_type='application/json')


def private(c, on):
    assert c.patch('/api/settings', json.dumps({'privacy': {'private_mode': on}}), content_type='application/json').status_code == 200


def test_photo_to_text_validates_images_and_never_calls_ai_in_demo_or_private_mode():
    c = coach()
    with patch('backend.aivana_notes.transcribe', return_value={'text': 'Mo [?] slant', 'uncertain_words': ['Mo'], 'warnings': []}) as call:
        private(c, True)  # the default
        assert post(c, '/api/notes/transcribe', {'images': [PNG], 'mode': 'live'}).status_code == 422
        private(c, False)
        assert post(c, '/api/notes/transcribe', {'images': [PNG], 'mode': 'demo'}).status_code == 422
        assert not call.called
        assert post(c, '/api/notes/transcribe', {'images': ['data:image/heic;base64,AAAA'], 'mode': 'live'}).status_code == 422
        assert post(c, '/api/notes/transcribe', {'images': [PNG] * 6, 'mode': 'live'}).status_code == 422
        live = post(c, '/api/notes/transcribe', {'images': [PNG], 'mode': 'live'}).json()
    assert live['uncertain_words'] == ['Mo', '[?]'] and call.call_args[0][0][0][0] == 'image/png'
    private(c, True)


def test_clean_transcript_turns_spoken_numbers_into_jerseys_in_code():
    c = coach()
    r = post(c, '/api/notes/clean-transcript', {'text': 'number four avery needs to run the slant by friday', 'mode': 'live'}).json()
    assert r['origin'] == 'demo' and '#4' in r['text']  # Private mode is on: code only
    assert {'before': 'number four', 'after': '#4', 'reason': 'Jersey number'} in r['changes']
    assert post(c, '/api/notes/clean-transcript', {'text': '', 'mode': 'demo'}).status_code == 422


def test_private_mode_means_no_ai_call_and_live_payloads_are_pseudonymized():
    from backend import aivana
    from backend.core import DEMO
    c = coach()
    sent = []

    def fake_send(endpoint, body):
        sent.append(json.dumps(body))
        raise aivana.AivanaError('stopped in test', 503)
    question = {'message': 'What should I do next with Jordan Ellis?', 'mode': 'live', 'page': 'home', 'context': {}, 'history': []}
    with patch.object(aivana, '_send', side_effect=fake_send), patch.dict('os.environ', {'AIVANA_API_KEY': 'test-only'}):
        r = post(c, '/api/assistant/message', question).json()
        assert sent == [] and r['origin'] == 'code'  # Private mode (default ON): nothing left the computer
        private(c, False)
        post(c, '/api/assistant/message', question)
        post(c, '/api/notes/clean-transcript', {'text': 'Jordan Ellis number two needs to run the slant', 'mode': 'live'})
    private(c, True)
    assert sent, 'Aivana was asked once Private mode was off'
    jordan = next(p for p in DEMO['players'] if p['id'] == 'p02')
    for payload in sent:
        assert 'Jordan Ellis' not in payload and jordan['name'].split()[1] not in payload  # names became codes


def test_recap_ask_answers_and_the_streamed_brief_on_django():
    from asgiref.sync import async_to_sync
    from django.test import AsyncClient
    c = coach()
    note = post(c, '/api/notes', {'notebook': 'personal', 'title': 'Practice', 'body': 'Avery needs to review the slant by Friday.'}).json()
    recap = post(c, f"/api/notes/{note['id']}/summarize", {'mode': 'live'}).json()
    assert recap['origin'] == 'demo' and c.get(f"/api/notes/{note['id']}").json()['summary']['origin'] == 'demo'
    asked = post(c, '/api/assistant/message', {'message': 'Add practice Tuesday 3:30', 'mode': 'demo', 'page': 'home', 'context': {}}).json()
    assert asked['confirm']['kind'] == 'add_event'  # nothing changes until the coach confirms
    meetings = c.get('/api/meetings').json()
    with_player = next(m for m in meetings if m['items'])
    session = c.cookies['ff_session'].value

    async def run():
        a = AsyncClient()
        a.cookies['ff_session'] = session
        r = await a.post(f"/api/players/{with_player['attendees'][0]}/prep", json.dumps({'mode': 'live', 'meeting_ids': [with_player['id']]}), content_type='application/json')
        if r.status_code != 200:
            return r.status_code, ''
        chunks = [chunk async for chunk in r.streaming_content] if r.is_async else list(r.streaming_content)
        return 200, b''.join(chunks).decode()
    status, body_text = async_to_sync(run)()
    if status == 422:
        pytest.skip('no non-sensitive record for this player in the seeded meeting')
    assert status == 200 and '"mode": "demo"' in body_text and 'event: done' in body_text  # Private mode: built by code
    jordan = Client()
    jordan.post('/api/auth/login', json.dumps({'email': 'jordan.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    assert post(jordan, '/api/assistant/message', {'message': 'hi', 'mode': 'demo'}).status_code == 403


def test_voice_cleanup_with_private_mode_on_uses_code_only_and_never_calls_aivana():
    import json as _json
    from unittest.mock import patch as _patch
    from django.conf import settings as _settings
    from django.test import Client as _Client
    c = _Client()
    c.post('/api/auth/login', _json.dumps({'email': 'coach.demo@bgsu.edu', 'password': _settings.DEMO_PASSWORD}), content_type='application/json')
    with _patch('backend.aivana_notes.clean_transcript', side_effect=AssertionError('no AI call in Private mode')):
        r = c.post('/api/notes/clean-transcript', _json.dumps({'text': 'number ten ran a nice slant', 'mode': 'live'}), content_type='application/json')
    assert r.status_code == 200 and r.json()['origin'] == 'demo'
