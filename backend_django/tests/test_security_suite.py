"""Security and isolation suite. Each test names one promise the app makes:

1. every API route (read from the URLconf, so new routes are covered automatically) refuses visitors who are not
   signed in, and players everywhere outside their own area;
2. one player can never read or change another player's notes, homework, chat, film or boards;
3. with Private mode on, no endpoint makes a call to Aivana;
4. with Private mode off, what is sent to Aivana carries codes instead of player names;
5. text written through the app is encrypted in the database file (no plaintext anywhere in it).
Synthetic data only; no network: Aivana's address is never reached (urlopen is replaced in every test that could call it).
"""
import json
import os
import re
import urllib.error
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import connection
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

from backend.core import DEMO

pytestmark = pytest.mark.django_db(transaction=True)
KEY = 'test-key-' + 'x' * 20   # a made-up Aivana key; nothing is ever sent


def client_for(who):
    c = Client()
    if who == 'anon':
        return c
    email = {'coach': 'coach.demo@bgsu.edu', 'jordan': 'jordan.demo@bgsu.edu', 'taylor': 'taylor.demo@bgsu.edu'}[who]
    role = 'coach' if who == 'coach' else 'player'
    r = c.post('/api/auth/login', json.dumps({'email': email, 'password': settings.DEMO_PASSWORD, 'role': role}), content_type='application/json')
    assert r.status_code == 200, r.content
    return c


def send(c, method, url, data=None):
    if method == 'get':
        return c.get(url)
    return getattr(c, method)(url, json.dumps(data or {}), content_type='application/json')


def set_private(c, on):
    assert send(c, 'patch', '/api/settings', {'privacy': {'private_mode': on}}).status_code == 200


# ---------- 1. every route from the URLconf ----------
SAMPLE = {'int': '1', 'str': 'x', 'slug': 'x', 'path': 'x'}


def api_routes():
    """(path, route) for every /api/ URL pattern, with sample values filled in."""
    out = []

    def walk(patterns, prefix=''):
        for p in patterns:
            if isinstance(p, URLResolver):
                walk(p.url_patterns, prefix + str(p.pattern))
            elif isinstance(p, URLPattern):
                route = prefix + str(p.pattern)
                route = re.sub(r'<(?:(\w+):)?(\w+)>', lambda m: SAMPLE.get(m.group(1) or 'str', 'x'), route)
                route = re.sub(r'\(\?P<\w+>[^)]*\)', 'p02', route).strip('^$')
                if route.startswith('api/'):
                    out.append('/' + route)
    walk(get_resolver().url_patterns)
    return sorted(set(out))


ROUTES = api_routes()
PUBLIC = {'/api/health', '/api/auth/csrf', '/api/auth/login', '/api/auth/demo', '/api/auth/join', '/api/auth/logout'}
PLAYER_OK = re.compile(r'^/api/(auth/|chat/|me$|me/|ai/status$|films/\d+/stream$|pack/)')


def test_the_route_list_is_read_from_the_urlconf_and_covers_every_area():
    assert len(ROUTES) > 80
    for area in ('meetings', 'notes', 'players', 'films', 'events', 'chat', 'me', 'team', 'assistant', 'strategy', 'settings'):
        assert any(f'/api/{area}' in r for r in ROUTES), area


@pytest.mark.parametrize('method', ['get', 'post'])
def test_every_route_refuses_visitors_who_are_not_signed_in(method):
    c = client_for('anon')
    leaks = []
    for url in ROUTES:
        if url in PUBLIC or url.startswith('/api/pack/'):
            continue
        status = send(c, method, url).status_code
        if status not in (401, 403, 404, 405):
            leaks.append((url, status))
    assert leaks == []


@pytest.mark.parametrize('method', ['get', 'post', 'put', 'delete'])
def test_every_coach_route_refuses_a_player(method):
    c = client_for('jordan')
    leaks = []
    for url in ROUTES:
        if PLAYER_OK.match(url) or url in PUBLIC:
            continue
        status = send(c, method, url).status_code
        if status not in (403, 404, 405):
            leaks.append((url, status))
    assert leaks == []


def test_every_route_opens_for_the_coach():
    c = client_for('coach')
    members_only = re.compile(r'^/api/chat/(chats|messages)/\d+')   # chats are members-only for coaches too (see the chat tests)
    refused = [(url, s) for url in ROUTES if not url.startswith('/api/me') and not members_only.match(url) and (s := c.get(url).status_code) in (401, 403)]
    assert refused == []   # the coach is never locked out of their own workspace (404 for made-up ids is fine)


# ---------- 2. one player never reaches another player's data ----------
def test_players_cannot_read_or_change_each_others_private_notes():
    jordan, taylor = client_for('jordan'), client_for('taylor')
    note = send(jordan, 'post', '/api/me/notes', {'body': 'Jordan only: ask about the trail technique'}).json()
    assert all(n['id'] != note['id'] for n in taylor.get('/api/me/notes').json())
    assert send(taylor, 'put', f"/api/me/notes/{note['id']}", {'body': 'changed'}).status_code == 404
    assert send(taylor, 'delete', f"/api/me/notes/{note['id']}").status_code == 404
    assert any(n['body'].startswith('Jordan only') for n in jordan.get('/api/me/notes').json())


def test_homework_is_only_the_players_own_and_never_sensitive():
    from meetings import store
    from backend.extraction import enrich_demo
    from backend.core import validate_meeting
    meeting = validate_meeting({'title': 'Iso check', 'date': '2026-11-20', 'meeting_type': 'group', 'attendees': ['p02', 'p06'],
                                'note': 'Jordan Ellis needs to watch the slant film. Taylor Hayes needs to stretch. Jordan Ellis should see the trainer about his ankle.'})
    players = [p for p in DEMO['players'] if p['id'] in ('p02', 'p06')]
    items = enrich_demo([
        {'kind': 'action', 'player_id': 'p02', 'text': 'Watch the slant film.', 'skill': 'Film Study', 'quote': 'Jordan Ellis needs to watch the slant film.'},
        {'kind': 'action', 'player_id': 'p06', 'text': 'Stretch.', 'skill': 'Recovery', 'quote': 'Taylor Hayes needs to stretch.'},
        {'kind': 'action', 'player_id': 'p02', 'text': 'See the trainer about the ankle.', 'skill': 'Recovery', 'quote': 'Jordan Ellis should see the trainer about his ankle.',
         'topic': 'Health & Injury Follow-up', 'sensitive': True}], meeting, players)
    store.save({**meeting, 'approved': True, 'origin': 'demo', 'items': items})
    jordan = [h['text'] for h in client_for('jordan').get('/api/me/homework').json()]
    taylor = [h['text'] for h in client_for('taylor').get('/api/me/homework').json()]
    assert 'Watch the slant film.' in jordan and 'Stretch.' not in jordan and not any('trainer' in t for t in jordan)
    assert 'Stretch.' in taylor and 'Watch the slant film.' not in taylor


def test_a_player_outside_a_chat_cannot_read_send_or_listen():
    coach, taylor = client_for('coach'), client_for('taylor')
    jordan_user = next(p for p in coach.get('/api/chat/people').json() if p.get('player_id') == 'p02' or 'Jordan' in p['name'])
    chat = send(coach, 'post', '/api/chat/direct', {'user_id': jordan_user['id']}).json()
    send(coach, 'post', f"/api/chat/chats/{chat['id']}/messages", {'text': 'Private to Jordan'})
    assert taylor.get(f"/api/chat/chats/{chat['id']}/messages").status_code == 403
    assert send(taylor, 'post', f"/api/chat/chats/{chat['id']}/messages", {'text': 'hi'}).status_code == 403
    assert taylor.get(f"/api/chat/chats/{chat['id']}").status_code == 403
    assert all(c['id'] != chat['id'] for c in taylor.get('/api/chat/chats').json())


def test_film_and_boards_reach_only_the_players_they_are_shared_with():
    coach, jordan = client_for('coach'), client_for('jordan')
    film = send(coach, 'post', '/api/films', {'title': 'Iso film', 'source_type': 'link', 'url': 'https://www.youtube.com/watch?v=aqz-KE-bpKQ', 'kind': 'practice', 'film_date': '2026-12-01'}).json()
    assert all(f['id'] != film['id'] for f in jordan.get('/api/me/films').json())
    assert jordan.get(f"/api/films/{film['id']}/stream").status_code == 403
    assert send(coach, 'put', f"/api/team/shares/film/{film['id']}", {'audience': 'team'}).status_code == 200
    assert any(f['id'] == film['id'] for f in jordan.get('/api/me/films').json())
    assert jordan.get(f"/api/films/{film['id']}").status_code == 403   # the coach's film record (notes, grades) stays closed
    assert jordan.get('/api/me/strategy/not-shared').status_code == 404


def test_a_newly_added_roster_player_with_an_account_sees_only_their_own_data():
    coach = client_for('coach')
    new = send(coach, 'post', '/api/players', {'first_name': 'Kendall', 'last_name': 'Brightwater', 'number': 47, 'position': 'LB', 'position_group': 'LB'}).json()['player']
    invite = send(coach, 'post', '/api/team/invites', {'player_id': new['id']}).json()
    newcomer = Client()
    r = send(newcomer, 'post', '/api/auth/join', {'code': invite['code'], 'email': 'kendall@example.com', 'password': 'a-long-test-password'})
    assert r.status_code == 200, r.content
    assert newcomer.get('/api/me').json()['player']['id'] == new['id']
    assert newcomer.get('/api/players').status_code == 403 and newcomer.get('/api/meetings').status_code == 403
    assert newcomer.get('/api/me/homework').json() == []


# ---------- 3. Private mode: no endpoint calls Aivana ----------
def ai_calls(coach):
    """Every endpoint that can call Aivana, in live mode, with what it needs."""
    note = send(coach, 'post', '/api/notes', {'title': 'Iso note', 'body': 'Jordan Ellis needs to run the slant. Number twelve was great.', 'notebook': 'player_meetings'}).json()
    film = send(coach, 'post', '/api/films', {'title': 'AI film', 'source_type': 'link', 'url': 'https://www.youtube.com/watch?v=aqz-KE-bpKQ', 'kind': 'game', 'film_date': '2026-12-01'}).json()
    send(coach, 'post', f"/api/films/{film['id']}/notes", {'t_seconds': 12, 'text': 'Jordan Ellis jumped the route.', 'player_ids': ['p02']})
    png = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4//8/AwAI/AL+p5qgoAAAAABJRU5ErkJggg=='
    meeting = {'title': 'AI meeting', 'date': '2026-11-20', 'meeting_type': 'individual', 'attendees': ['p02'], 'note': 'Jordan Ellis needs to watch the red zone film.'}
    return [
        ('post', '/api/extract', {**meeting, 'mode': 'live'}),
        ('post', '/api/notes/clean-transcript', {'text': 'number twelve needs to run the slant', 'mode': 'live'}),
        ('post', '/api/notes/transcribe', {'images': [png], 'mode': 'live'}),
        ('post', f"/api/notes/{note['id']}/summarize", {'mode': 'live'}),
        ('post', '/api/assistant/message', {'message': 'What should Jordan Ellis work on next and why?', 'mode': 'live', 'history': []}),
        ('post', '/api/assistant', {'player_id': 'p02', 'question': 'What did I tell Jordan Ellis?', 'mode': 'live'}),
        ('post', '/api/players/p02/prep', {'mode': 'live'}),
        ('post', f"/api/films/{film['id']}/recap", {'mode': 'live'}),
    ]


def run_all(coach, calls):
    out = []
    for method, url, data in calls:
        r = send(coach, method, url, data)
        content = b''.join(r.streaming_content) if getattr(r, 'streaming', False) else r.content
        out.append((url, r.status_code, content))
    return out


def test_private_mode_makes_zero_aivana_calls_on_every_ai_endpoint():
    coach = client_for('coach')
    set_private(coach, True)
    calls = ai_calls(coach)
    with patch.dict(os.environ, {'AIVANA_API_KEY': KEY}), patch('urllib.request.urlopen') as network:
        results = run_all(coach, calls)
    assert network.call_count == 0
    assert all(status < 500 for _, status, _ in results), [(u, s) for u, s, _ in results]


# ---------- 4. pseudonymized payloads ----------
def test_payloads_sent_to_aivana_carry_codes_not_player_names():
    coach = client_for('coach')
    set_private(coach, False)
    calls = ai_calls(coach)
    sent = []

    def capture(req, *a, **k):
        sent.append((req.full_url, (req.data or b'').decode('utf-8')))
        raise urllib.error.HTTPError(req.full_url, 500, 'test stop', {}, None)   # stop here; nothing leaves the computer
    with patch.dict(os.environ, {'AIVANA_API_KEY': KEY}), patch('urllib.request.urlopen', side_effect=capture):
        run_all(coach, calls)
    set_private(coach, True)
    assert len({url for url, _ in sent}) >= 1 and len(sent) >= 5   # most AI endpoints really tried to send
    full_names = [p['name'] for p in DEMO['players']]
    last_names = [p['name'].split()[-1] for p in DEMO['players']]
    for url, body in sent:
        for name in full_names + last_names:
            assert not re.search(rf'\b{re.escape(name)}\b', body), f'{name} was in the payload to {url}'


# ---------- 5. encryption at rest ----------
MARK = 'Zqxmarker'


def test_text_written_through_the_app_never_appears_in_the_database_file():
    with patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': Fernet.generate_key().decode()}):
        coach, jordan = client_for('coach'), client_for('jordan')
        assert send(coach, 'post', '/api/notes', {'title': f'{MARK} title', 'body': f'{MARK} body', 'notebook': 'personal'}).status_code == 201
        assert send(coach, 'post', '/api/players', {'first_name': MARK, 'last_name': 'Brightwater', 'number': 48, 'position': 'LB', 'position_group': 'LB'}).status_code == 201
        assert send(jordan, 'post', '/api/me/notes', {'body': f'{MARK} player note'}).status_code == 201
        people = coach.get('/api/chat/people').json()
        other = next(p for p in people if p.get('id') and p['role'] == 'player')
        chat = send(coach, 'post', '/api/chat/direct', {'user_id': other['id']}).json()
        assert send(coach, 'post', f"/api/chat/chats/{chat['id']}/messages", {'text': f'{MARK} message'}).status_code == 201
        with connection.cursor() as cur:
            tables = [t for t in connection.introspection.table_names(cur)]
            found = []
            for table in tables:
                cols = [c.name for c in connection.introspection.get_table_description(cur, table)]
                for col in cols:
                    cur.execute(f'SELECT COUNT(*) FROM "{table}" WHERE CAST("{col}" AS TEXT) LIKE %s', [f'%{MARK}%'])
                    if cur.fetchone()[0]:
                        found.append(f'{table}.{col}')
        assert found == []


# ---------- benchmark replay ----------
def test_benchmark_replay_keeps_the_measured_extraction_accuracy():
    """The saved Aivana answers for the 21 synthetic football notes, re-checked with today's code (no AI call):
    a change that loses homework or matches the wrong records shows up here."""
    import sys
    from pathlib import Path
    root = Path(settings.BASE_DIR).parent
    sys.path.insert(0, str(root / 'scripts'))
    from benchmark_extraction import score
    from backend.extraction import normalize_records
    run = json.loads((root / 'docs/benchmarks/football-v2-r4-2026-11-21.json').read_text(encoding='utf-8'))
    meetings = {m['id']: m for m in json.loads((root / 'data/synthetic/meetings.json').read_text(encoding='utf-8'))}
    roster = json.loads((root / 'data/synthetic/roster.json').read_text(encoding='utf-8'))
    expected = json.loads((root / 'data/synthetic/expected.json').read_text(encoding='utf-8'))
    tp = actual = found_actions = 0
    for case in run['cases']:
        m = meetings[case['id']]
        players = [p for p in roster if p['id'] in m['attendees']]
        for payload in case['raw']:
            items, _, errors = normalize_records(payload, m, players)
            if not errors:
                break
        counts = score(m, expected[case['id']]['items'], items)['counts']
        tp += counts['true_positive']
        actual += counts['actual']
        found_actions += counts['action_true_positive']
    assert (tp, actual) == (80, 119)   # STATS-REPORT.md: 80 correct records of 119
    assert found_actions == 69         # all 69 homework items found
