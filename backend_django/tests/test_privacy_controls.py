"""Health and insurance sentences are held back before extraction; unapproved drafts can be deleted after a set time."""
import json
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from backend.health_filter import hold_back
from meetings import store
from meetings.models import ExtractionRun
from notes import service as notes_service
from tests.test_security_suite import client_for, send

pytestmark = pytest.mark.django_db

NOTE = ('Jordan Ellis needs to watch the slant film by Friday. Jordan Ellis should see the trainer about his ankle.\n'
        'His insurance form is missing. Great hands at practice today.')


def test_hold_back_removes_only_health_and_insurance_sentences():
    text, held = hold_back(NOTE)
    assert held == ['Jordan Ellis should see the trainer about his ankle.', 'His insurance form is missing.']
    assert 'trainer' not in text and 'insurance' not in text
    assert 'Jordan Ellis needs to watch the slant film by Friday.' in text and 'Great hands at practice today.' in text
    assert hold_back('Run the drill twice.') == ('Run the drill twice.', [])


def _extract(coach):
    return send(coach, 'post', '/api/extract', {'mode': 'live', 'meeting_type': 'individual', 'date': '2026-11-17',
                                               'attendees': ['p02'], 'note': NOTE, 'title': 'Check-in'})


def _capture():
    sent = []

    class Done:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def close(self):
            pass

        def read(self, *a):
            return json.dumps({'structured': {'records': []}, 'finish_reason': 'stop'}).encode()

    def fake(req, timeout=None):
        sent.append(json.loads(req.data))
        return Done()
    return sent, fake


def test_extraction_never_sends_health_sentences_when_on(monkeypatch):
    monkeypatch.setenv('AIVANA_API_KEY', 'test-only-not-secret')
    coach = client_for('coach')
    assert send(coach, 'patch', '/api/settings', {'privacy': {'private_mode': False}}).status_code == 200
    assert notes_service.settings()['privacy']['hold_back_health'] is True   # on by default
    sent, fake = _capture()
    with patch('urllib.request.urlopen', fake):
        r = _extract(coach)
    assert r.status_code == 200, r.content
    body = json.dumps([b['prompt'] for b in sent])   # the note goes in the prompt (the fixed instructions mention the words)
    assert sent and 'trainer' not in body and 'ankle' not in body and 'insurance' not in body and 'slant' in body
    assert any('2 sentences about health or insurance' in w for w in r.json()['warnings'])
    # turned off by the coach: the whole note is sent (names still replaced by codes)
    send(coach, 'patch', '/api/settings', {'privacy': {'hold_back_health': False}})
    sent.clear()
    with patch('urllib.request.urlopen', fake):
        _extract(coach)
    assert 'trainer' in json.dumps([b['prompt'] for b in sent])


def test_old_unapproved_drafts_are_deleted_only_when_the_coach_sets_days():
    old = (datetime.now() - timedelta(days=40)).isoformat()
    ExtractionRun.objects.create(id='old-draft', body={'created_at': old})
    ExtractionRun.objects.create(id='old-saved', body={'created_at': old}, saved_meeting_id='m1')
    ExtractionRun.objects.create(id='new-draft', body={'created_at': datetime.now().isoformat()})
    assert store.delete_old_drafts(None) == 0                       # off by default: nothing is deleted
    assert store.delete_old_drafts(30) == 1
    assert set(ExtractionRun.objects.values_list('id', flat=True)) == {'old-saved', 'new-draft'}


def test_retention_setting_is_checked():
    coach = client_for('coach')
    assert send(coach, 'patch', '/api/settings', {'privacy': {'keep_drafts_days': 0}}).status_code in (400, 422)
    assert send(coach, 'patch', '/api/settings', {'privacy': {'keep_drafts_days': 'x'}}).status_code in (400, 422)
    r = send(coach, 'patch', '/api/settings', {'privacy': {'keep_drafts_days': 30}})
    assert r.status_code == 200 and r.json()['privacy']['keep_drafts_days'] == 30
