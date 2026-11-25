"""Accounts, roles, invites and what a player may see. The server enforces it, not the page."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import auth_routes, strategy
from backend.auth import DEMO_PASSWORD, Accounts, AuthError, hash_password, verify_password
from backend.core import DEMO, Store, validate_meeting
from backend.extraction import enrich_demo
from backend.film import FilmRoom
from backend.notebook import Notebook

ROSTER = {p['id'] for p in DEMO['players']}


def build(directory):
    db = Path(directory) / 'auth.sqlite3'
    store, notebook = Store(db), Notebook(db)
    film = FilmRoom(db, Path(directory) / 'film')
    accounts = Accounts(db)
    accounts.seed_demo()
    app = FastAPI()
    auth_routes.install(app, accounts, store, notebook, film, lambda: ROSTER)

    @app.get('/api/meetings')  # stands in for every coach-only route
    def meetings():
        return store.list()
    return app, accounts, store, film


def item(i, pid, kind='action', **kw):
    return {**i, 'player_id': pid, 'player_ids': None, 'kind': kind, **kw}


class PasswordTests(unittest.TestCase):
    def test_hash_is_salted_and_verifies(self):
        a, b = hash_password('correct horse battery'), hash_password('correct horse battery')
        self.assertNotEqual(a, b)
        self.assertNotIn('correct horse', a)
        self.assertTrue(verify_password('correct horse battery', a))
        self.assertFalse(verify_password('wrong horse battery', a))
        self.assertFalse(verify_password('x', 'not-a-hash'))


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'COACH_AUTH_DISABLED': '0'})
        self.env.start()
        self.dir = tempfile.TemporaryDirectory()
        self.app, self.accounts, self.store, self.film = build(self.dir.name)

    def tearDown(self):
        self.env.stop()
        self.dir.cleanup()

    def client(self, email=None, role=None):
        c = TestClient(self.app)
        if email:
            r = c.post('/api/auth/login', json={'email': email, 'password': DEMO_PASSWORD, 'role': role})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn('httponly', r.headers['set-cookie'].lower())
            self.assertIn('samesite=strict', r.headers['set-cookie'].lower())
        return c

    def test_wrong_password_role_mismatch_and_rate_limit(self):
        c = self.client()
        self.assertEqual(c.post('/api/auth/login', json={'email': 'coach.demo@bgsu.edu', 'password': 'nope-nope-nope'}).status_code, 401)
        self.assertEqual(c.post('/api/auth/login', json={'email': 'nobody@bgsu.edu', 'password': 'nope-nope-nope'}).status_code, 401)
        mismatch = c.post('/api/auth/login', json={'email': 'jordan.demo@bgsu.edu', 'password': DEMO_PASSWORD, 'role': 'coach'})
        self.assertEqual(mismatch.status_code, 403)
        self.assertIn('player account', mismatch.json()['detail'])
        self.assertEqual(c.get('/api/meetings').status_code, 401)  # no session, no data
        for _ in range(5):
            c.post('/api/auth/login', json={'email': 'taylor.demo@bgsu.edu', 'password': 'wrong-password-1'})
        self.assertEqual(c.post('/api/auth/login', json={'email': 'taylor.demo@bgsu.edu', 'password': DEMO_PASSWORD}).status_code, 429)

    def test_demo_demo_follows_the_toggle_only_when_turned_on(self):
        c = self.client()
        self.assertEqual(c.post('/api/auth/login', json={'email': 'demo', 'password': 'demo', 'role': 'coach'}).status_code, 401)  # off by default
        with patch.dict(os.environ, {'DEMO_LOGIN': '1'}):
            coach = c.post('/api/auth/login', json={'email': 'demo', 'password': 'demo', 'role': 'coach'}).json()['user']
            self.assertEqual((coach['role'], coach['email']), ('coach', 'coach.demo@bgsu.edu'))
            player = self.client().post('/api/auth/login', json={'email': 'Demo ', 'password': 'demo', 'role': 'player'}).json()['user']
            self.assertEqual((player['role'], player['player_id']), ('player', 'p02'))
            self.assertEqual(self.client().post('/api/auth/login', json={'email': 'demo', 'password': 'wrong', 'role': 'coach'}).status_code, 401)
            # real accounts keep their role check
            self.assertEqual(self.client().post('/api/auth/login', json={'email': 'jordan.demo@bgsu.edu', 'password': DEMO_PASSWORD, 'role': 'coach'}).status_code, 403)

    def test_logout_ends_the_session(self):
        c = self.client('coach.demo@bgsu.edu', 'coach')
        self.assertEqual(c.get('/api/auth/me').json()['user']['role'], 'coach')
        c.post('/api/auth/logout')
        self.assertEqual(c.get('/api/meetings').status_code, 401)

    def test_player_sees_only_own_non_private_homework_and_no_coach_routes(self):
        meeting = validate_meeting(DEMO['samples'][1])
        base = enrich_demo(DEMO['samples'][1]['items'], meeting, [p for p in DEMO['players'] if p['id'] in meeting['attendees']])[0]
        ids = meeting['attendees']
        self.assertIn('p02', ids)
        other = next(p for p in ids if p != 'p02')
        items = [item({**base, 'id': 'mine'}, 'p02', text='Watch two coverage clips'),
                 item({**base, 'id': 'theirs'}, other, text='Other player task'),
                 item({**base, 'id': 'private'}, 'p02', text='Private follow-up', sensitive=True),
                 item({**base, 'id': 'health'}, 'p02', text='Ankle check with trainer', topic='Health & Injury Follow-up'),
                 item({**base, 'id': 'praise'}, 'p02', kind='praise', text='Great effort', due_date=None, deadline_text=None)]
        self.store.save({**meeting, 'approved': True, 'items': items})
        jordan = self.client('jordan.demo@bgsu.edu', 'player')
        homework = jordan.get('/api/me/homework').json()
        self.assertEqual([h['text'] for h in homework], ['Watch two coverage clips'])
        self.assertNotIn('quote', homework[0])
        for path in ('/api/meetings', '/api/team/accounts', '/api/team/invites'):
            self.assertEqual(jordan.get(path).status_code, 403, path)
        self.assertEqual(jordan.get('/api/me').json()['player']['id'], 'p02')
        # a coach can't use the player pages, and a player can't read another player's notes
        coach = self.client('coach.demo@bgsu.edu', 'coach')
        self.assertEqual(coach.get('/api/me/homework').status_code, 403)
        note = jordan.post('/api/me/notes', json={'body': 'My own note'}).json()
        taylor = self.client('taylor.demo@bgsu.edu', 'player')
        self.assertEqual(taylor.get('/api/me/notes').json(), [])
        self.assertEqual(taylor.put(f"/api/me/notes/{note['id']}", json={'body': 'x'}).status_code, 404)
        self.assertEqual(taylor.delete(f"/api/me/notes/{note['id']}").status_code, 404)
        self.assertEqual([n['body'] for n in jordan.get('/api/me/notes').json()], ['My own note'])

    def test_only_shared_boards_and_films_reach_players(self):
        from tests.test_strategy import sample
        board = strategy.save_board(self.store, sample())
        hidden = strategy.save_board(self.store, {**sample(), 'title': 'Coach only'})
        film = self.film.create_film({'title': 'Scrimmage film', 'kind': 'practice', 'status': 'todo', 'film_date': '2026-11-20', 'source_type': 'link', 'url': 'https://youtu.be/dQw4w9WgXcQ', 'player_ids': []}, ROSTER)
        coach = self.client('coach.demo@bgsu.edu', 'coach')
        jordan = self.client('jordan.demo@bgsu.edu', 'player')
        taylor = self.client('taylor.demo@bgsu.edu', 'player')
        self.assertEqual(jordan.get('/api/me/strategy').json(), [])
        self.assertEqual(coach.put(f"/api/team/shares/strategy/{board['id']}", json={'audience': ['p02']}).status_code, 200)
        self.assertEqual(coach.put(f"/api/team/shares/film/{film['id']}", json={'audience': 'team'}).status_code, 200)
        self.assertEqual([b['id'] for b in jordan.get('/api/me/strategy').json()], [board['id']])
        self.assertEqual(jordan.get(f"/api/me/strategy/{board['id']}").json()['title'], board['title'])
        self.assertEqual(jordan.get(f"/api/me/strategy/{hidden['id']}").status_code, 404)
        self.assertEqual(taylor.get('/api/me/strategy').json(), [])  # shared with Jordan only
        self.assertEqual([f['title'] for f in taylor.get('/api/me/films').json()], ['Scrimmage film'])
        self.assertEqual(jordan.put(f"/api/team/shares/strategy/{hidden['id']}", json={'audience': 'team'}).status_code, 403)
        coach.put(f"/api/team/shares/strategy/{board['id']}", json={'audience': 'none'})
        self.assertEqual(jordan.get('/api/me/strategy').json(), [])

    def test_invites_link_players_and_cannot_be_reused(self):
        coach = self.client('coach.demo@bgsu.edu', 'coach')
        invite = coach.post('/api/team/invites', json={'player_id': 'p03'}).json()
        self.assertRegex(invite['code'], r'^FALCON-[A-Z2-9]{6}$')
        new = self.client()
        bad = new.post('/api/auth/join', json={'code': 'FALCON-XXXXXX', 'email': 'new.player@bgsu.edu', 'password': 'a-long-password'})
        self.assertEqual(bad.status_code, 404)
        joined = new.post('/api/auth/join', json={'code': invite['code'].lower(), 'email': 'new.player@bgsu.edu', 'password': 'a-long-password'})
        self.assertEqual(joined.status_code, 200, joined.text)
        self.assertEqual((joined.json()['user']['role'], joined.json()['user']['player_id']), ('player', 'p03'))
        again = self.client().post('/api/auth/join', json={'code': invite['code'], 'email': 'other@bgsu.edu', 'password': 'a-long-password'})
        self.assertEqual(again.status_code, 410)
        revoked = coach.post('/api/team/invites', json={}).json()
        coach.post(f"/api/team/invites/{revoked['code']}/revoke")
        self.assertEqual(self.client().post('/api/auth/join', json={'code': revoked['code'], 'email': 'x@bgsu.edu', 'password': 'a-long-password'}).status_code, 410)
        # a team invite (no player) gives an unlinked account until the coach links it
        team = coach.post('/api/team/invites', json={}).json()
        unlinked = self.client()
        unlinked.post('/api/auth/join', json={'code': team['code'], 'email': 'walk.on@bgsu.edu', 'password': 'a-long-password'})
        self.assertEqual(unlinked.get('/api/me/homework').status_code, 403)
        account = next(a for a in coach.get('/api/team/accounts').json() if a['email'] == 'walk.on@bgsu.edu')
        self.assertEqual(coach.patch(f"/api/team/accounts/{account['id']}", json={'player_id': 'p02'}).status_code, 409)  # Jordan already has one
        self.assertEqual(coach.patch(f"/api/team/accounts/{account['id']}", json={'player_id': 'p04'}).status_code, 200)

    def test_emails_are_not_stored_in_plain_text_when_a_key_is_set(self):
        from cryptography.fernet import Fernet
        with patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': Fernet.generate_key().decode()}):
            with tempfile.TemporaryDirectory() as d:
                accounts = Accounts(Path(d) / 'a.sqlite3')
                accounts.create_user('secret.player@bgsu.edu', 'a-long-password', 'player', 'p05', 'Secret Name')
                raw = (Path(d) / 'a.sqlite3').read_bytes()
                self.assertNotIn(b'secret.player', raw)
                self.assertNotIn(b'Secret Name', raw)
                self.assertEqual(accounts.accounts()[0]['email'], 'secret.player@bgsu.edu')
                with self.assertRaises(AuthError):
                    accounts.create_user('secret.player@bgsu.edu', 'a-long-password', 'player')


if __name__ == '__main__':
    unittest.main()
