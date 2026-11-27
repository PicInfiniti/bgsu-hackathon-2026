"""Strategy boards on Django models (ported from tests/test_strategy.py): revisions and conflicts, copies, validation
without writes, coach-only HTTP, encrypted at rest, and sharing to players."""
import json
import os

import pytest
from django.conf import settings
from django.db import connection
from django.test import Client

from backend.strategy import StrategyConflict
from boards import service
from boards.models import Board
from tests_support import board_sample as sample

pytestmark = pytest.mark.django_db(transaction=True)


def test_roundtrip_revision_copy_and_isolation_from_meeting_records():
    from meetings import store
    before = store.all_meetings()
    board = service.save_board(sample())
    assert board['revision'] == 1
    edited = service.save_board({**board, 'mode': 'review', 'title': 'Game review'}, board['id'])
    assert edited['revision'] == 2 and service.get_board(board['id']) == edited
    with pytest.raises(StrategyConflict):
        service.save_board(board, board['id'])
    duplicate = service.save_board({**edited, 'title': 'Copy'})
    assert duplicate['id'] != board['id']
    assert len(service.list_boards()) == 2 and 'drawings' not in service.list_boards()[0]
    assert store.all_meetings() == before
    if os.environ.get('DATA_ENCRYPTION_KEY'):
        with connection.cursor() as cur:
            cur.execute('SELECT body FROM boards_board')
            assert all('Game review' not in r[0] for r in cur.fetchall())


def test_invalid_boards_fail_without_writes():
    for change in [{'title': ''}, {'date': '2026-02-30'}, {'mode': 'unknown'}, {'los': float('nan')}, {'snap': 'yes'},
                   {'markers': [dict(sample()['markers'][0], player_id='unknown')]},
                   {'drawings': [dict(sample()['drawings'][0], color='url(script)')]}]:
        with pytest.raises(ValueError):
            service.save_board({**sample(), **change})
    assert Board.objects.count() == 0


def test_http_create_read_update_conflict_and_coach_only():
    c = Client()
    c.post('/api/auth/login', json.dumps({'email': 'coach.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    made = c.post('/api/strategy-boards', json.dumps(sample()), content_type='application/json')
    assert made.status_code == 201
    board = made.json()
    assert [b['id'] for b in c.get('/api/strategy-boards').json()] == [board['id']]
    updated = c.put(f"/api/strategy-boards/{board['id']}", json.dumps({**board, 'title': 'New'}), content_type='application/json')
    assert updated.status_code == 200 and updated.json()['revision'] == 2
    assert c.put(f"/api/strategy-boards/{board['id']}", json.dumps(board), content_type='application/json').status_code == 409
    assert c.get('/api/strategy-boards/missing').status_code == 404
    assert c.post('/api/strategy-boards', json.dumps({**sample(), 'mode': 'x'}), content_type='application/json').status_code == 422
    jordan = Client()
    jordan.post('/api/auth/login', json.dumps({'email': 'jordan.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    assert jordan.get('/api/strategy-boards').status_code == 403
    c.put(f"/api/team/shares/strategy/{board['id']}", json.dumps({'audience': 'team'}), content_type='application/json')
    assert jordan.get(f"/api/me/strategy/{board['id']}").json()['title'] == 'New'
