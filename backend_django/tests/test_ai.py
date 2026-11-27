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
