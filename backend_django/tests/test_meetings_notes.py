"""Meetings and the notebook on Django models (ported from tests/test_core.py, tests/test_extraction.py approval,
tests/test_notebook.py and tests/test_profile_notebook.py): approval rules, duplicates, completion, versions,
pen/photos, folders, settings, the bell, encryption at rest, and players kept out."""
import base64
import json
import os
from datetime import date, timedelta

import pytest
from django.conf import settings
from django.db import connection
from django.test import Client

from backend.core import DEMO, DuplicateMeeting, validate_meeting
from backend.extraction import enrich_demo
from backend.notebook import MAX_VERSIONS
from meetings import store
from notes import service as nb

pytestmark = pytest.mark.django_db(transaction=True)
PNG = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
                                                  + b'\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x35\x81\x84\x00\x00\x00\x00IEND\xaeB`\x82').decode()


def coach():
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json').status_code == 200
    return c


def sample_meeting():
    sample = DEMO['samples'][0]
    meeting = validate_meeting(sample)
    players = [p for p in DEMO['players'] if p['id'] in meeting['attendees']]
    return {**meeting, 'approved': True, 'origin': 'demo', 'items': enrich_demo(sample['items'], meeting, players)}


def test_approval_completion_and_duplicates():
    from meetings.models import Meeting
    Meeting.objects.all().delete()
    raw = sample_meeting()
    saved = store.save(raw)
    assert len(store.all_meetings()) == 1
    item = next(i for i in saved['items'] if i['kind'] == 'action')
    store.complete(saved['id'], item['id'], True)
    assert next(i for i in store.all_meetings()[0]['items'] if i['id'] == item['id'])['completed'] is True
    store.complete(saved['id'], item['id'], False)
    with pytest.raises(KeyError):
        store.complete(saved['id'], 'nope', True)
    with pytest.raises(ValueError):
        store.complete(saved['id'], item['id'], 'true')
    with pytest.raises(DuplicateMeeting):
        store.save(raw)  # the same meeting approved twice would double the homework
    with pytest.raises(ValueError):
        store.save({**raw, 'approved': False})  # unapproved records cannot save


def test_extraction_draft_must_match_and_can_only_be_approved_once_over_http():
    from meetings.models import Meeting, RecordEdit
    Meeting.objects.all().delete()
    c = coach()
    sample = DEMO['samples'][0]
    meeting = {k: sample[k] for k in ('title', 'date', 'meeting_type', 'attendees', 'note')}
    draft = c.post('/api/extract', json.dumps({**meeting, 'mode': 'demo'}), content_type='application/json').json()
    assert draft['origin'] == 'demo' and draft['items'] and draft['extraction_id']
    body = {**meeting, 'approved': True, 'origin': 'demo', 'extraction_id': draft['extraction_id'], 'items': draft['items'][:-1]}
    changed = c.post('/api/meetings', json.dumps({**body, 'title': 'Changed'}), content_type='application/json')
    assert changed.status_code == 422 and 'Meeting changed' in changed.json()['detail']
    saved = c.post('/api/meetings', json.dumps(body), content_type='application/json')
    assert saved.status_code == 201
    assert set(RecordEdit.objects.filter(meeting_id=saved.json()['id']).values_list('change_type', flat=True)) == {'unchanged', 'deleted'}
    again = c.post('/api/meetings', json.dumps(body), content_type='application/json')
    assert again.status_code in (409, 422)
    assert c.post('/api/meetings', json.dumps({**body, 'origin': 'aivana', 'extraction_id': None}), content_type='application/json').status_code == 422
    item = next(i for i in saved.json()['items'] if i['kind'] == 'action')
    done = c.patch(f"/api/meetings/{saved.json()['id']}/items/{item['id']}", json.dumps({'completed': True}), content_type='application/json')
    assert done.status_code == 200
    with connection.cursor() as cur:  # the records are encrypted at rest
        cur.execute('SELECT body FROM meetings_meeting')
        bodies = [r[0] for r in cur.fetchall()]
    if os.environ.get('DATA_ENCRYPTION_KEY'):
        assert all(b.startswith('enc:v1:') for b in bodies)


def test_versions_keep_saves_and_restore_adds_a_version():
    note = nb.create_note({'notebook': 'personal', 'title': 'Install', 'body': 'v0', 'input_method': 'type',
                           'versions': [{'body': 'draft one', 'source': 'typing'}]})
    for n in range(MAX_VERSIONS + 20):
        nb.add_version(note['id'], {'body': f'typing {n}', 'source': 'typing'})
    versions = nb.versions(note['id'])
    assert len(versions) == MAX_VERSIONS and 'save' in [v['source'] for v in versions]
    assert versions[-1]['body'] == f'typing {MAX_VERSIONS + 19}'
    restored = nb.restore_version(note['id'], versions[-5]['id'])
    assert restored['body'] == versions[-5]['body'] and nb.versions(note['id'])[-1]['source'] == 'restore'


def test_pen_strokes_and_photo_attachments_are_stored(tmp_path, settings):
    settings.NOTE_FILES_DIR = str(tmp_path)
    note = nb.create_note({'notebook': 'team_strategy', 'title': 'Red zone', 'body': 'slant', 'input_method': 'pen',
                           'strokes': [{'color': 'black', 'points': [[1, 2, 0, 0.5], [3, 4, 16, 0.6]]}],
                           'attachments': [{'kind': 'ink', 'data_url': PNG}, {'kind': 'photo', 'data_url': PNG}]})
    assert note['strokes'][0]['points'][1] == [3, 4, 16, 0.6]
    assert sorted(a['kind'] for a in note['attachments']) == ['ink', 'photo']
    assert nb.attachment_path(note['id'], note['attachments'][0]['id']).is_file()
    c = coach()
    r = c.get(f"/api/notes/{note['id']}/attachments/{note['attachments'][0]['id']}")
    assert r.status_code == 200
    r.close()  # Windows: let the file go before it is deleted
    with pytest.raises(ValueError):
        nb.create_note({'notebook': 'personal', 'body': 'x', 'attachments': [{'kind': 'photo', 'data_url': 'data:image/gif;base64,R0lG'}]})
    nb.delete_note(note['id'])
    with pytest.raises(KeyError):
        nb.get_note(note['id'])


def test_folders_move_filter_search_archive_and_safe_delete():
    a = nb.create_note({'notebook': 'personal', 'title': 'Blitz idea', 'body': 'Zero pressure on 3rd and long'})
    b = nb.create_note({'notebook': 'team_strategy', 'title': 'Red zone', 'body': 'Fade to the boundary'})
    folder = nb.create_folder({'name': 'Week 12'})
    with pytest.raises(ValueError):
        nb.create_folder({'name': 'week 12'})
    with pytest.raises(ValueError):
        nb.create_folder({'name': 'Private'})
    before = nb.get_note(a['id'])
    moved = nb.move_note(a['id'], folder['id'])
    assert moved['folder_id'] == folder['id']
    for key in ('title', 'body', 'notebook', 'updated_at', 'meeting_id', 'version_count'):
        assert moved[key] == before[key]
    assert [n['id'] for n in nb.list_notes(folder=str(folder['id']))] == [a['id']]
    assert b['id'] in [n['id'] for n in nb.list_notes(folder='none')]
    assert [n['id'] for n in nb.list_notes(search='fade')] == [b['id']]
    assert nb.list_notes(folder=str(folder['id']), search='fade') == []
    assert nb.update_folder(folder['id'], {'name': 'Rivalry week'})['name'] == 'Rivalry week'
    nb.update_folder(folder['id'], {'archived': True})
    assert nb.folders() == []
    with pytest.raises(ValueError):
        nb.move_note(b['id'], folder['id'])
    assert nb.get_note(a['id'])['folder_id'] == folder['id']
    assert nb.delete_folder(folder['id']) == {'moved_to_no_folder': 1}
    assert nb.get_note(a['id'])['folder_id'] is None


def test_settings_tours_privacy_and_the_bell():
    s = nb.settings()
    assert (s['privacy']['export_names'], s['privacy']['private_mode'], s['calendar']['default_view'], s['tours']) == (False, True, 'week', {})
    s = nb.update_settings({'profile': {'name': 'Coach Hayes', 'role': 'Position coach'}, 'team': {'name': 'Falcons'},
                            'calendar': {'default_view': 'month', 'show_homework': False}, 'privacy': {'export_names': True}})
    assert (s['profile']['role'], s['team']['name'], s['calendar'], s['privacy']['export_names']) == ('Position coach', 'Falcons', {'default_view': 'month', 'show_homework': False}, True)
    assert nb.update_settings({'tour': {'id': 'welcome', 'state': 'dismissed'}})['tours'] == {'welcome': 'dismissed'}
    assert nb.update_settings({'tour': {'id': 'welcome', 'state': None}})['tours'] == {}
    for bad in ({'profile': {'role': 'Boss'}}, {'calendar': {'default_view': 'year'}}, {'privacy': {'export_names': 'yes'}}, {'tour': {'id': 'x', 'state': 'done'}}):
        with pytest.raises(ValueError):
            nb.update_settings(bad)
    c = coach()
    late_day = (date.today() - timedelta(days=3)).isoformat()
    store.save({'title': 'Travel forms', 'date': (date.today() - timedelta(days=5)).isoformat(), 'meeting_type': 'individual', 'attendees': ['p01'],
                'note': 'Avery turns in the travel form.', 'approved': True, 'origin': 'manual',
                'items': [{'player_id': 'p01', 'kind': 'action', 'text': 'Travel form', 'skill': 'Other', 'quote': 'Avery turns in the travel form.', 'due_date': late_day}]})
    bell = c.get('/api/notifications').json()
    late = [n for n in bell['items'] if n['kind'] == 'late' and n['link'] == 'player:p01']
    assert late and late[0]['text'].startswith('Homework late:') and bell['unread'] >= 1
    c.post('/api/notifications/read', json.dumps({}), content_type='application/json')
    assert c.get('/api/notifications').json()['unread'] == 0
    c.patch('/api/settings', json.dumps({'notification_kinds': {'late': False}}), content_type='application/json')
    assert not [n for n in c.get('/api/notifications').json()['items'] if n['kind'] == 'late']


def test_notes_routes_are_coach_only_and_encrypted():
    c = coach()
    made = c.post('/api/notes', json.dumps({'notebook': 'personal', 'title': 'SECRET TITLE', 'body': 'SECRET BODY'}), content_type='application/json')
    assert made.status_code == 201
    assert c.get(f"/api/notes/{made.json()['id']}").json()['body'] == 'SECRET BODY'
    if os.environ.get('DATA_ENCRYPTION_KEY'):
        with connection.cursor() as cur:
            cur.execute('SELECT title, body FROM notes_note WHERE id = %s', [made.json()['id']])
            title, body = cur.fetchone()
        assert 'SECRET' not in title and 'SECRET' not in body
    jordan = Client()
    jordan.post('/api/auth/login', json.dumps({'email': 'jordan.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    for path in ('/api/notes', f"/api/notes/{made.json()['id']}", '/api/folders', '/api/settings', '/api/notifications', '/api/players/status'):
        assert jordan.get(path).status_code == 403, path
