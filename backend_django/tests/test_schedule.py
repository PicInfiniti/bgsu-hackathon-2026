"""Schedule as Django models (ported from tests/test_notebook.py events/ics, tests/test_profile_notebook.py games played,
and tests/test_schedule_tools.py checklist/to-do)."""
import json
from datetime import date, timedelta

import pytest
from django.conf import settings
from django.test import Client

from backend.core import DEMO
from schedule import service
from schedule.models import Event

pytestmark = pytest.mark.django_db(transaction=True)


def coach():
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json').status_code == 200
    return c


def post(c, url, body):
    return c.post(url, json.dumps(body), content_type='application/json')


def test_events_crud_and_repeat_weekly_expansion():
    Event.objects.all().delete()
    c = coach()
    created = post(c, '/api/events', {'type': 'practice', 'title': 'Practice (pads)', 'start_at': '2026-11-03T15:30', 'duration_min': 120,
                                      'audience': 'group:WR', 'repeat_weekly': True})
    assert created.status_code == 201
    event = created.json()
    listed = [i for i in c.get('/api/events', {'from': '2026-11-01', 'to': '2026-11-21'}).json()['items'] if i['source'] == 'event']
    assert [i['date'] for i in listed] == ['2026-11-03', '2026-11-10', '2026-11-17']
    patched = c.patch(f"/api/events/{event['id']}", json.dumps({'title': 'Practice (shells)', 'repeat_weekly': False}), content_type='application/json').json()
    assert (patched['title'], patched['repeat_weekly']) == ('Practice (shells)', 0)
    assert len([i for i in c.get('/api/events', {'from': '2026-11-01', 'to': '2026-11-21'}).json()['items'] if i['source'] == 'event']) == 1
    assert post(c, '/api/events', {'type': 'party', 'title': 'x', 'start_at': '2026-11-03T15:30'}).status_code == 422
    assert post(c, '/api/events', {'type': 'game', 'title': ' ', 'start_at': '2026-11-03T15:30'}).status_code == 422
    assert c.delete(f"/api/events/{event['id']}").status_code == 204
    assert c.get(f"/api/events/{event['id']}").status_code == 404
    assert c.get('/api/events').status_code == 422  # from/to are required


def test_ics_export_route_and_coach_todos_stay_in_the_app():
    c = coach()
    post(c, '/api/events', {'type': 'game', 'title': 'Game day · vs. North', 'start_at': '2026-11-21T13:00', 'duration_min': 180})
    r = c.get('/api/events/export.ics')
    assert r.status_code == 200 and r['Content-Type'].startswith('text/calendar') and 'attachment' in r['Content-Disposition']
    assert 'SUMMARY:Game day · vs. North' in r.content.decode()
    today = date.today()
    todo = post(c, '/api/events', {'type': 'other', 'title': 'Confirm bus time', 'start_at': f'{today.isoformat()}T07:00', 'duration_min': 15, 'todo': True}).json()
    assert 'Confirm bus time' in [i['title'] for i in c.get('/api/schedule/checklist').json()['groups']['today']]
    c.patch(f"/api/events/{todo['id']}", json.dumps({'done': True}), content_type='application/json')
    assert 'Confirm bus time' not in [i['title'] for i in c.get('/api/schedule/checklist').json()['groups']['today']]
    export = c.get('/api/events/export.ics', {'from': (today - timedelta(days=1)).isoformat(), 'to': (today + timedelta(days=1)).isoformat()}).content.decode()
    assert 'Confirm bus time' not in export


def test_official_games_only_and_nothing_without_a_list():
    ids = {p['id'] for p in DEMO['players']}
    pid = DEMO['players'][0]['id']
    GameEvents = service
    g1 = GameEvents.create_event({'type': 'game', 'title': 'vs Kent', 'start_at': '2026-11-07T15:30'})
    g2 = GameEvents.create_event({'type': 'game', 'title': 'at Akron', 'start_at': '2026-11-14T15:30'})
    assert (g1['opponent'], g1['home_away'], g2['home_away']) == ('Kent', 'home', 'away')
    scrim = GameEvents.create_event({'type': 'scrimmage', 'title': 'Spring scrimmage', 'start_at': '2026-11-01T10:00'})
    assert service.games_played(pid) is None
    with pytest.raises(ValueError):
        service.save_game_list(scrim['id'], '2026-11-01', [pid], ids)
    service.save_game_list(g1['id'], '2026-11-07', [pid], ids)
    assert service.games_played(pid) == {'played': 1, 'of': 1}
    service.save_game_list(g2['id'], '2026-11-14', [], ids)
    assert service.games_played(pid) == {'played': 1, 'of': 2}
    service.save_game_list(g2['id'], '2026-11-14', [pid, pid], ids)
    assert service.games_played(pid) == {'played': 2, 'of': 2}
    with pytest.raises(ValueError):
        service.save_game_list(g1['id'], '2026-11-07', ['nobody'], ids)


def test_played_and_development_routes_and_players_cannot_see_the_coach_schedule():
    c = coach()
    game = post(c, '/api/events', {'type': 'game', 'title': 'vs Kent', 'start_at': '2026-11-07T15:30'}).json()
    pid = DEMO['players'][0]['id']
    saved = c.put(f"/api/events/{game['id']}/played", json.dumps({'date': '2026-11-07', 'player_ids': [pid]}), content_type='application/json').json()
    assert saved['player_ids'] == [pid]
    assert c.get(f"/api/events/{game['id']}/played", {'date': '2026-11-07'}).json()['player_ids'] == [pid]
    assert c.get(f'/api/players/{pid}/development').json()['games_played'] == {'played': 1, 'of': 1}  # read through the old route code
    assert c.put(f"/api/events/{game['id']}/played", json.dumps({'date': '2026-11-07', 'player_ids': ['zz']}), content_type='application/json').status_code == 422
    jordan = Client()
    jordan.post('/api/auth/login', json.dumps({'email': 'jordan.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    assert jordan.get('/api/events', {'from': '2026-11-01', 'to': '2026-11-30'}).status_code == 403
    assert jordan.get('/api/me/calendar', {'start': '2026-11-01', 'end': '2026-11-30'}).status_code == 200  # the team calendar, read from the Django models
    titles = [e['title'] for e in jordan.get('/api/me/calendar', {'start': '2026-11-01', 'end': '2026-11-30'}).json()]
    assert 'vs Kent' in titles
