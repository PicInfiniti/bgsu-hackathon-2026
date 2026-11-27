"""Phase D1: Django serves every route at the same address. Sign-in, CSRF and the access rules are Django's;
the route code is the tested code from backend/ (whose own tests also run under this environment)."""
import json

import pytest
from django.conf import settings
from django.test import Client

from backend import strategy

pytestmark = pytest.mark.django_db(transaction=True)
PW = settings.DEMO_PASSWORD


def signed_in(who, csrf=False):
    c = Client(enforce_csrf_checks=csrf)
    if csrf:
        c.get('/api/auth/csrf')
        r = c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': PW}), content_type='application/json',
                   HTTP_X_CSRFTOKEN=c.cookies['csrftoken'].value)
    else:
        r = c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': PW}), content_type='application/json')
    assert r.status_code == 200
    return c


def post(c, url, data, **kw):
    return c.post(url, json.dumps(data), content_type='application/json', **kw)


def test_coach_routes_work_through_django_with_the_same_json():
    coach = signed_in('coach')
    players = coach.get('/api/players').json()
    assert len(players) >= 25 and {'id', 'name', 'number'} <= set(players[0])
    assert coach.get('/api/meta/categories').json()['schema_version'] == 2
    meetings = coach.get('/api/meetings').json()
    assert isinstance(meetings, list)
    note = post(coach, '/api/notes', {'title': 'Django note', 'body': 'Worked on footwork.', 'notebook': 'personal'})
    assert note.status_code == 201, note.content
    got = coach.get(f"/api/notes/{note.json()['id']}").json()
    assert got['title'] == 'Django note'
    assert coach.get('/api/notes/999999').status_code == 404  # errors keep the {"detail": ...} shape
    assert 'detail' in coach.get('/api/notes/999999').json()
    assert coach.get('/api/does-not-exist').status_code == 404


def test_changes_need_the_csrf_token_and_a_session():
    anonymous = Client()
    assert anonymous.get('/api/meetings').status_code == 401
    coach = signed_in('coach', csrf=True)
    assert post(coach, '/api/notes', {'title': 'x', 'body': 'y', 'notebook': 'personal'}).status_code == 403  # no token
    assert post(coach, '/api/notes', {'title': 'x', 'body': 'y', 'notebook': 'personal'}, HTTP_X_CSRFTOKEN=coach.cookies['csrftoken'].value).status_code == 201


def test_players_are_kept_to_their_own_pages():
    jordan = signed_in('jordan')
    for path in ('/api/meetings', '/api/notes', '/api/players', '/api/settings', '/api/films', '/api/strategy-boards', '/api/events?from=2026-11-01&to=2026-11-30'):
        assert jordan.get(path).status_code == 403, path
    assert jordan.get('/api/me').json()['player']['id'] == 'p02'
    assert jordan.get('/api/me/homework').status_code == 200
    note = post(jordan, '/api/me/notes', {'body': 'My own note'}).json()
    taylor = signed_in('taylor')
    assert taylor.get('/api/me/notes').json() == []
    assert taylor.put(f"/api/me/notes/{note['id']}", json.dumps({'body': 'x'}), content_type='application/json').status_code == 404


def test_only_shared_boards_reach_players():
    from features.bridge import legacy
    from tests_support import board_sample
    from boards import service as board_service
    board = board_service.save_board(board_sample())
    coach, jordan = signed_in('coach'), signed_in('jordan')
    assert jordan.get('/api/me/strategy').json() == []
    assert coach.put(f"/api/team/shares/strategy/{board['id']}", json.dumps({'audience': ['p02']}), content_type='application/json').status_code == 200
    assert [b['id'] for b in jordan.get('/api/me/strategy').json()] == [board['id']]
    assert signed_in('taylor').get('/api/me/strategy').json() == []
    assert jordan.put(f"/api/team/shares/strategy/{board['id']}", json.dumps({'audience': 'team'}), content_type='application/json').status_code == 403


def test_streamed_preparation_brief_streams_through_django():
    """The SSE brief arrives as a stream through Django (one event loop, as on the real server)."""
    from asgiref.sync import async_to_sync
    from django.test import AsyncClient

    coach = signed_in('coach')
    meetings = coach.get('/api/meetings').json()
    with_player = next((m for m in meetings if m['items']), None)
    assert with_player, 'the seeded practice meetings should be there'
    pid = with_player['attendees'][0]
    session = coach.cookies['ff_session'].value

    async def run():
        c = AsyncClient()
        c.cookies['ff_session'] = session
        r = await c.post(f'/api/players/{pid}/prep', json.dumps({'mode': 'demo', 'meeting_ids': [with_player['id']], 'purpose': 'meeting'}),
                         content_type='application/json')
        chunks = [chunk async for chunk in r.streaming_content] if r.is_async else list(r.streaming_content)
        return r['Content-Type'], b''.join(chunks).decode()
    ctype, body = async_to_sync(run)()
    assert ctype.startswith('text/event-stream')
    assert 'event: context' in body and 'event: delta' in body and 'event: done' in body
