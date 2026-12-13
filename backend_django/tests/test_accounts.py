"""Phase C: accounts, roles, invites, sign-in limit, CSRF, security headers, admin, encryption.
Ported from the FastAPI tests in tests/test_auth.py (same behaviour, same URLs)."""
import json
import os
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import connection
from django.test import Client

from accounts.models import Invite, User

PW = settings.DEMO_PASSWORD
pytestmark = pytest.mark.django_db


def client(enforce_csrf=False):
    return Client(enforce_csrf_checks=enforce_csrf)


def post(c, url, data=None, **kw):
    return c.post(url, json.dumps(data or {}), content_type='application/json', **kw)


def signed_in(who, role=None):
    c = client()
    r = post(c, '/api/auth/login', {'email': f'{who}.demo@bgsu.edu', 'password': PW, **({'role': role} if role else {})})
    assert r.status_code == 200, r.content
    cookie = r.cookies['ff_session']
    assert cookie['httponly'] and cookie['samesite'] == 'Strict'
    return c


def test_passwords_use_argon2_and_are_salted():
    u = User.objects.get(email_key__isnull=False, role='coach')
    assert u.password.startswith('argon2')
    other = User.objects.create_user('a@bgsu.edu', 'same-password-123')
    again = User.objects.create_user('b@bgsu.edu', 'same-password-123')
    assert other.password != again.password and 'same-password' not in other.password


def test_wrong_password_role_mismatch_and_no_session():
    c = client()
    assert post(c, '/api/auth/login', {'email': 'coach.demo@bgsu.edu', 'password': 'nope-nope-nope'}).status_code == 401
    assert post(c, '/api/auth/login', {'email': 'nobody@bgsu.edu', 'password': 'nope-nope-nope'}).status_code == 401
    r = post(c, '/api/auth/login', {'email': 'jordan.demo@bgsu.edu', 'password': PW, 'role': 'coach'})
    assert r.status_code == 403 and 'player account' in r.json()['detail']
    assert c.get('/api/team/accounts').status_code == 401


def test_five_failures_block_sign_in_for_fifteen_minutes():
    c = client()
    for _ in range(5):
        post(c, '/api/auth/login', {'email': 'taylor.demo@bgsu.edu', 'password': 'wrong-password-1'})
    r = post(c, '/api/auth/login', {'email': 'taylor.demo@bgsu.edu', 'password': PW})
    assert r.status_code == 429
    from axes.models import AccessAttempt
    assert not any('taylor' in (a.username or '') for a in AccessAttempt.objects.all())  # stored as a hash


def test_logout_ends_the_session_and_me_reports_the_account():
    c = signed_in('coach', 'coach')
    assert c.get('/api/auth/me').json()['user']['role'] == 'coach'
    post(c, '/api/auth/logout')
    assert c.get('/api/auth/me').status_code == 401
    assert c.get('/api/team/accounts').status_code == 401


def test_demo_login_follows_the_toggle_only_when_turned_on():
    with patch.dict(os.environ, {'DEMO_LOGIN': ''}):
        assert post(client(), '/api/auth/login', {'email': 'demo', 'password': 'demo', 'role': 'coach'}).status_code == 401
    with patch.dict(os.environ, {'DEMO_LOGIN': '1'}):
        coach = post(client(), '/api/auth/login', {'email': 'demo', 'password': 'demo', 'role': 'coach'}).json()['user']
        assert (coach['role'], coach['email']) == ('coach', 'coach.demo@bgsu.edu')
        player = post(client(), '/api/auth/login', {'email': 'Demo ', 'password': 'demo', 'role': 'player'}).json()['user']
        assert (player['role'], player['player_id']) == ('player', 'p02')
        assert post(client(), '/api/auth/login', {'email': 'demo', 'password': 'wrong', 'role': 'coach'}).status_code == 401
        assert post(client(), '/api/auth/login', {'email': 'jordan.demo@bgsu.edu', 'password': PW, 'role': 'coach'}).status_code == 403


def test_csrf_is_required_for_changes():
    c = client(enforce_csrf=True)
    assert post(c, '/api/auth/login', {'email': 'coach.demo@bgsu.edu', 'password': PW}).status_code == 403  # no token
    c.get('/api/auth/csrf')
    token = c.cookies['csrftoken'].value
    assert post(c, '/api/auth/login', {'email': 'coach.demo@bgsu.edu', 'password': PW}, HTTP_X_CSRFTOKEN=token).status_code == 200
    token = c.cookies['csrftoken'].value  # rotated at sign-in
    assert post(c, '/api/team/invites', {}).status_code == 403
    assert post(c, '/api/team/invites', {}, HTTP_X_CSRFTOKEN=token).status_code == 201


def test_players_cannot_use_coach_routes_or_admin():
    jordan = signed_in('jordan', 'player')
    for path in ('/api/team/accounts', '/api/team/invites', '/api/meetings', '/api/settings'):
        assert jordan.get(path).status_code == 403, path
    assert jordan.get('/admin/').status_code == 302  # sent to the admin sign-in page, never inside
    coach = signed_in('coach', 'coach')
    assert coach.get('/admin/').status_code == 200


def test_invites_link_players_and_cannot_be_reused():
    coach = signed_in('coach', 'coach')
    invite = post(coach, '/api/team/invites', {'player_id': 'p03'}).json()
    assert invite['code'].startswith('FALCON-') and len(invite['code']) == 13
    assert post(client(), '/api/auth/join', {'code': 'FALCON-XXXXXX', 'email': 'n@bgsu.edu', 'password': 'a-long-password'}).status_code == 404
    joined = post(client(), '/api/auth/join', {'code': invite['code'].lower(), 'email': 'new.player@bgsu.edu', 'password': 'a-long-password'})
    assert joined.status_code == 200 and joined.json()['user']['player_id'] == 'p03'
    assert post(client(), '/api/auth/join', {'code': invite['code'], 'email': 'o@bgsu.edu', 'password': 'a-long-password'}).status_code == 410
    revoked = post(coach, '/api/team/invites', {}).json()
    post(coach, f"/api/team/invites/{revoked['code']}/revoke")
    assert post(client(), '/api/auth/join', {'code': revoked['code'], 'email': 'x@bgsu.edu', 'password': 'a-long-password'}).status_code == 410
    team = post(coach, '/api/team/invites', {}).json()
    walk_on = client()
    post(walk_on, '/api/auth/join', {'code': team['code'], 'email': 'walk.on@bgsu.edu', 'password': 'a-long-password'})
    assert walk_on.get('/api/me/homework').status_code == 403  # not linked yet
    account = next(a for a in coach.get('/api/team/accounts').json() if a['email'] == 'walk.on@bgsu.edu')
    assert coach.patch(f"/api/team/accounts/{account['id']}", json.dumps({'player_id': 'p02'}), content_type='application/json').status_code == 409
    assert coach.patch(f"/api/team/accounts/{account['id']}", json.dumps({'player_id': 'p04'}), content_type='application/json').status_code == 200
    assert Invite.objects.get(code=invite['code']).state == 'used'


def test_emails_and_names_are_encrypted_at_rest():
    with patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': Fernet.generate_key().decode()}):
        User.objects.create_user('secret.player@bgsu.edu', 'a-long-password', 'player', 'p05', 'Secret Name')
        with connection.cursor() as cur:
            cur.execute("SELECT email, name FROM accounts_user WHERE player_id = 'p05'")
            email, name = cur.fetchone()
        assert email.startswith('enc:v1:') and 'secret' not in email and 'Secret' not in name
        assert User.objects.get(player_id='p05').email == 'secret.player@bgsu.edu'


def test_security_headers():
    r = client().get('/api/health')
    assert r.json()['ok'] is True
    assert r['X-Frame-Options'] == 'DENY' and r['X-Content-Type-Options'] == 'nosniff'
    assert r['Referrer-Policy'] == 'no-referrer' and r['Cache-Control'] == 'no-store'
    assert 'Access-Control-Allow-Origin' not in r


def test_tour_is_remembered_per_account_and_replay_forgets_it():
    from django.test import Client
    from django.conf import settings as dj

    def client_for(who):
        c = Client()
        assert c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': dj.DEMO_PASSWORD}), content_type='application/json').status_code == 200
        return c

    def tour(c, body):
        return c.post('/api/auth/tour', json.dumps(body), content_type='application/json')

    coach, jordan, taylor = client_for('coach'), client_for('jordan'), client_for('taylor')
    assert coach.get('/api/auth/me').json()['user']['tours'] == {}  # first sign-in: the tour starts
    assert tour(coach, {'id': 'coach', 'state': 'done'}).json() == {'tours': {'coach': 'done'}}
    assert coach.get('/api/auth/me').json()['user']['tours'] == {'coach': 'done'}
    assert jordan.get('/api/auth/me').json()['user']['tours'] == {}  # another account still sees it once
    assert tour(jordan, {'id': 'player', 'state': 'dismissed'}).status_code == 200
    assert taylor.get('/api/auth/me').json()['user']['tours'] == {}
    assert tour(jordan, {'id': 'coach', 'state': 'done'}).status_code == 422  # a player has no coach tour
    assert tour(coach, {'id': 'coach', 'state': 'maybe'}).status_code == 422
    assert tour(coach, {'id': 'coach', 'state': None}).json() == {'tours': {}}  # Replay tour
    assert Client().post('/api/auth/tour', json.dumps({'id': 'coach', 'state': 'done'}), content_type='application/json').status_code in (401, 403)
