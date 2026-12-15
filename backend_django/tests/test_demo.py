"""The public online demo (DEMO_MODE=1): made-up data only, demo buttons, no AI, nothing uploaded, deleted or invited."""
import json

import pytest
from django.core.management import call_command
from django.test import Client, override_settings

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def demo_container(monkeypatch, settings):
    monkeypatch.setenv('DEMO_RESET_ALLOWED', '1')
    settings.DEMO_SANDBOXES = False   # these tests cover the shared demo; test_demo_sandboxes.py covers private copies


def test_reset_needs_the_container_lock_too(monkeypatch):
    from django.core.management.base import CommandError
    monkeypatch.delenv('DEMO_RESET_ALLOWED')
    with override_settings(DEMO_MODE=True), pytest.raises(CommandError):
        call_command('reset_demo')


def post(c, url, body=None, method='post'):
    return getattr(c, method)(url, json.dumps(body or {}), content_type='application/json')


def demo_client(role):
    c = Client()
    r = post(c, '/api/auth/demo', {'role': role})
    assert r.status_code == 200, r.content
    return c


def test_reset_refuses_without_demo_mode_so_it_can_never_empty_a_real_notebook():
    from django.core.management.base import CommandError
    with pytest.raises(CommandError):
        call_command('reset_demo')


@override_settings(DEMO_MODE=True)
def test_demo_reset_seeds_only_made_up_data_and_demo_buttons_sign_in():
    from accounts.models import User
    from accounts import demo
    call_command('reset_demo')
    emails = sorted(u.email for u in User.objects.all())
    assert emails == sorted(demo.DEMO_EMAILS.values()) and all(e.endswith('@demo.example.com') for e in emails)
    coach, player = demo_client('coach'), demo_client('player')
    assert coach.get('/api/auth/me').json()['user']['role'] == 'coach'
    assert player.get('/api/auth/me').json()['user']['player_id'] == 'p02'
    assert coach.get('/api/notes').json() and coach.get('/api/films').json() and coach.get('/api/strategy-boards').json()
    assert player.get('/api/me/films').json() and player.get('/api/me/strategy').json() and coach.get('/api/chat/chats').json()
    assert Client().get('/api/health').json()['demo'] is True
    assert post(Client(), '/api/auth/demo', {'role': 'admin'}).status_code == 422


def test_demo_buttons_do_nothing_outside_the_demo():
    assert post(Client(), '/api/auth/demo', {'role': 'coach'}).status_code == 404


@override_settings(DEMO_MODE=True)
def test_demo_blocks_uploads_deleting_invites_signups_private_mode_off_and_calls():
    call_command('reset_demo')
    coach = demo_client('coach')
    note = coach.get('/api/notes').json()[0]
    assert coach.delete(f"/api/notes/{note['id']}").status_code == 403
    assert post(coach, '/api/team/invites', {'player_id': 'p09'}).status_code == 403
    assert post(Client(), '/api/auth/join', {'email': 'x@y.z', 'password': 'p' * 12, 'code': 'FALCON-AAAAAA'}).status_code == 403
    film = coach.get('/api/films').json()[0]
    assert coach.post(f"/api/films/{film['id']}/upload", b'video', content_type='application/octet-stream').status_code == 403
    assert post(coach, '/api/notes', {'notebook': 'personal', 'title': 'x', 'body': 'y',
                                      'attachments': [{'kind': 'photo', 'data': 'data:image/png;base64,AAAA'}]}).status_code == 403
    assert post(coach, '/api/settings', {'privacy': {'private_mode': False}}, 'patch').status_code == 403
    assert coach.get('/api/settings').json()['privacy']['private_mode'] is True
    assert 'TURN' in coach.get('/api/chat/call-config').json()['disabled']
    assert Client().get('/admin/').status_code == 404
    # trying things still works: a typed note is saved (and undone at the next reset)
    assert post(coach, '/api/notes', {'notebook': 'personal', 'title': 'Visitor note', 'body': 'Hello'}).status_code == 201


@override_settings(DEMO_MODE=True)
def test_private_mode_is_forced_on_in_the_demo_even_if_the_setting_says_off():
    from ai.adapters import sync_private_mode
    from notes import service
    service.update_settings({'privacy': {'private_mode': False, 'export_names': False}})
    assert sync_private_mode() is True


def test_healthz_and_built_page_routes():
    assert Client().get('/healthz', HTTP_HOST='internal-10-0-0-1').content == b'ok'
    r = Client().get('/workspace')
    assert r.status_code in (200, 404)  # 200 once frontend/dist is built


def test_socket_origin_allows_the_same_site_only():
    from chat.consumers import origin_allowed
    with override_settings(ALLOWED_HOSTS=['.onrender.com', 'localhost']):
        assert origin_allowed('https://falcon-demo.onrender.com', 'falcon-demo.onrender.com')
        assert not origin_allowed('https://evil.example', 'falcon-demo.onrender.com')
        assert not origin_allowed('https://falcon-demo.onrender.com', 'other.onrender.com')
        assert origin_allowed('http://127.0.0.1:5175', '127.0.0.1:8002')
