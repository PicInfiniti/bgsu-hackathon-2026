"""Roster as Django models (ported from tests/test_profile_notebook.py RosterTests + the players routes test)."""
import json

import pytest
from django.conf import settings
from django.test import Client

from backend import core
from backend.core import DEMO
from roster import service
from roster.models import Player

pytestmark = pytest.mark.django_db(transaction=True)
BASE_COUNT = 25


@pytest.fixture(autouse=True)
def plain_roster():
    service.apply()
    yield
    Player.objects.all().delete()
    service.apply()  # back to the plain synthetic roster for other tests


def coach():
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json').status_code == 200
    return c


def test_add_edit_inactive_and_next_season_keep_the_same_id():
    taken = DEMO['players'][0]
    player, warnings = service.create({'first_name': 'Sam', 'last_name': 'Ortiz', 'number': taken['number'], 'position': 'WR', 'position_group': 'WR',
                                       'class_year': 'Junior', 'height': "6'1", 'weight': '185'})
    assert len(DEMO['players']) == BASE_COUNT + 1 and player['id'] in core.PLAYERS
    assert (player['height'], player['weight'], player['class_year']) == ('6\'1"', '185', 'Junior')
    assert len(warnings) == 1  # duplicate number in the same season is a warning, not a block
    edited, _ = service.update(player['id'], {'number': 98, 'active': False})
    assert (edited['id'], edited['number'], edited['active']) == (player['id'], 98, False)
    assert player['id'] in core.PLAYERS  # inactive players stay valid for their history
    rolled, _ = service.next_season(player['id'])
    assert (rolled['id'], int(rolled['season'])) == (player['id'], int(player['season']) + 1)
    service.apply()  # "reopen": rebuilt from the database
    assert (service.get(player['id'])['number'], service.get(player['id'])['active']) == (98, False)


def test_editing_a_demo_player_overrides_without_a_new_id_and_names_are_encrypted():
    from django.db import connection
    first = DEMO['players'][0]
    edited, _ = service.update(first['id'], {'last_name': 'Brookes'})
    assert edited['id'] == first['id'] and edited['name'].endswith('Brookes') and len(DEMO['players']) == BASE_COUNT
    with connection.cursor() as cur:
        cur.execute('SELECT last_name FROM roster_player WHERE id = %s', [first['id']])
        stored = cur.fetchone()[0]
    import os
    if os.environ.get('DATA_ENCRYPTION_KEY'):
        assert stored.startswith('enc:v1:') and 'Brookes' not in stored


def test_validation():
    good = {'first_name': 'Sam', 'last_name': 'Ortiz', 'number': 12, 'position': 'QB', 'position_group': 'QB'}
    for bad in ({**good, 'first_name': ''}, {**good, 'last_name': 'R2D2'}, {**good, 'number': 100}, {**good, 'number': -1}, {**good, 'number': 'ten'},
                {**good, 'position': 'Wizard'}, {**good, 'position_group': 'XX'}, {**good, 'season': '26'}, {**good, 'height': 'tall'},
                {**good, 'weight': '20'}, {**good, 'class_year': 'Fifth'}, {**good, 'active': 'no'}):
        with pytest.raises(ValueError):
            service.create(bad)
    assert len(DEMO['players']) == BASE_COUNT


def test_team_meeting_needs_active_players_only():
    active = [p['id'] for p in DEMO['players']]
    service.update(active[-1], {'active': False})
    meeting = {'title': 'Team', 'note': 'Good week.', 'date': '2026-11-20', 'meeting_type': 'team', 'attendees': active[:-1]}
    assert core.validate_meeting(meeting)['attendees'] == active[:-1]


def test_players_routes_and_coach_only():
    c = coach()
    made = c.post('/api/players', json.dumps({'first_name': 'Sam', 'last_name': 'Ortiz', 'number': 4, 'position': 'WR', 'position_group': 'WR'}),
                  content_type='application/json')
    assert made.status_code == 201
    body = made.json()
    assert len(body['warnings']) == 1
    pid = body['player']['id']
    assert pid in [p['id'] for p in c.get('/api/players').json()]
    off = c.patch(f'/api/players/{pid}', json.dumps({'active': False}), content_type='application/json').json()['player']
    assert off['active'] is False
    nxt = c.post(f'/api/players/{pid}/next-season').json()['player']
    assert (nxt['id'], int(nxt['season'])) == (pid, int(body['player']['season']) + 1)
    assert c.post('/api/players', json.dumps({'first_name': 'X', 'last_name': 'Y', 'number': 120, 'position': 'WR', 'position_group': 'WR'}),
                  content_type='application/json').status_code == 422
    assert c.patch('/api/players/p99', json.dumps({'active': False}), content_type='application/json').status_code == 404
    film = c.post('/api/films', json.dumps({'title': 'x', 'source_type': 'link', 'url': 'https://youtu.be/dQw4w9WgXcQ', 'film_date': '2026-11-20',
                                            'kind': 'game', 'player_ids': [pid]}), content_type='application/json')
    assert film.status_code == 201  # an added player is valid in the Film room too
    jordan = Client()
    jordan.post('/api/auth/login', json.dumps({'email': 'jordan.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    assert jordan.get('/api/players').status_code == 403
