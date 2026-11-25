"""Privacy: encryption at rest, pseudonymized AI requests, Private mode and HTTP headers."""
import os as _os
_os.environ.setdefault('COACH_AUTH_DISABLED', '1')  # these tests call the API without signing in; test_auth.py checks sign-in
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from cryptography.fernet import Fernet

from backend import aivana, security
from backend.core import DEMO, Store
from backend.notebook import Notebook
from backend.security import PREFIX, Pseudonymizer

KEY = Fernet.generate_key().decode()
PLAYER = DEMO['players'][1]  # Jordan Ellis, #12


def raw_values(path, sql):
    with closing(sqlite3.connect(path)) as db:
        return [r[0] for r in db.execute(sql)]


class EncryptionTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': KEY})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_round_trip_and_nothing_readable_on_disk(self):
        self.assertTrue(security.encryption_enabled())
        sealed = security.seal('Jordan Ellis: run 20 curls')
        self.assertTrue(sealed.startswith(PREFIX))
        self.assertNotIn('Jordan', sealed)
        self.assertEqual(security.unseal(sealed), 'Jordan Ellis: run 20 curls')
        self.assertEqual(security.unseal('plain old text'), 'plain old text')  # older rows still read
        self.assertEqual(security.load(security.dump({'a': [1, 'é']})), {'a': [1, 'é']})
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 's.sqlite3')
            store, nb = Store(path), Notebook(path)
            store.seed_pack()
            note = nb.create_note({'notebook': 'player_meetings', 'title': 'Jordan check-in', 'body': 'Jordan Ellis must run 20 curls by Friday.'})
            nb.update_note(note['id'], {'body': 'Jordan Ellis must run 25 curls by Friday.'})
            self.assertEqual(nb.get_note(note['id'])['body'], 'Jordan Ellis must run 25 curls by Friday.')
            self.assertEqual([v['body'] for v in nb.versions(note['id'])][-1], 'Jordan Ellis must run 25 curls by Friday.')
            self.assertEqual(len(store.list()), len(DEMO['meetings']))  # meetings decrypt on read
            for sql in ('SELECT body FROM meetings', 'SELECT title FROM notes', 'SELECT body FROM notes', 'SELECT body FROM note_versions'):
                for value in raw_values(path, sql):
                    self.assertTrue(value.startswith(PREFIX), sql)
                    self.assertNotIn('Jordan', value)
                    self.assertNotIn('Avery', value)

    def test_wrong_key_refuses_to_read(self):
        sealed = security.seal('secret note')
        with patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': Fernet.generate_key().decode()}):
            with self.assertRaises(RuntimeError):
                security.unseal(sealed)

    def test_migration_encrypts_old_plain_rows_and_keeps_a_backup(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'old.sqlite3')
            with patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': ''}):
                Store(path).seed_pack()  # written without a key: plain text
                Notebook(path).create_note({'notebook': 'personal', 'body': 'Jordan Ellis: watch film'})
            self.assertFalse(raw_values(path, 'SELECT body FROM meetings')[0].startswith(PREFIX))
            script = os.path.join(os.path.dirname(__file__), '..', 'scripts', 'encrypt_existing_data.py')
            env = {**os.environ, 'DATA_ENCRYPTION_KEY': KEY, 'COACH_ENV_FILE': os.path.join(d, 'absent.env'), 'PYTHONIOENCODING': 'utf-8'}
            out = subprocess.run([sys.executable, script, '--db', path], capture_output=True, text=True, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(all(v.startswith(PREFIX) for v in raw_values(path, 'SELECT body FROM meetings')))
            self.assertTrue(all(v.startswith(PREFIX) for v in raw_values(path, 'SELECT body FROM notes')))
            self.assertTrue(any(name.startswith('old.sqlite3-backup') for name in os.listdir(d)))
            self.assertEqual(Notebook(path).list_notes()[0]['body'], 'Jordan Ellis: watch film')


class PseudonymTests(unittest.TestCase):
    def test_codes_replace_names_nicknames_and_jerseys_and_map_back_exactly(self):
        pseudo = Pseudonymizer(DEMO['players'])
        text = f"{PLAYER['name']} needs route depth. {PLAYER['name'].split()[0]}, #{PLAYER['number']} and {PLAYER['nickname']} too."
        masked = pseudo.mask_text(text)
        for word in (PLAYER['name'], PLAYER['name'].split()[0], PLAYER['name'].split()[1], f"#{PLAYER['number']}"):
            self.assertNotIn(word, masked)
        self.assertEqual(pseudo.unmask_text(masked), text)
        self.assertEqual(set(pseudo.roster_codes()), {PLAYER['id']})

    def test_no_real_name_reaches_aivana(self):
        sent = {}

        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload

            def read(self, *a):
                return self.payload.encode()

            def __iter__(self):
                return iter([])

            def close(self):
                pass

        def fake_send(endpoint, body):
            sent['body'] = json.dumps(body, ensure_ascii=False)
            code = next(c for c in json.loads(json.dumps(body))['system'].split('"') if c.startswith(PLAYER['id'].upper()))
            answer = {'finish_reason': 'stop', 'structured': {'records': [{'mention': code, 'source_text': f'{code} must run 20 curls by Friday.'}], 'warnings': []}}
            return FakeResponse(json.dumps(answer))

        meeting = {'title': 'WR check-in', 'date': '2026-11-21', 'meeting_type': 'individual', 'attendees': [PLAYER['id']],
                   'note': f"{PLAYER['name']} must run 20 curls by Friday. #{PLAYER['number']} looked sharp."}
        security.set_private_mode(False)
        try:
            with patch.object(aivana, '_send', fake_send):
                result = aivana.extract(meeting, [PLAYER])
        finally:
            security.set_private_mode(True)
        for p in DEMO['players']:
            self.assertNotIn(p['name'], sent['body'])
            self.assertNotIn(p['name'].split()[-1], sent['body'])
        self.assertNotIn(f"#{PLAYER['number']}", sent['body'])
        self.assertEqual(result['records'][0]['mention'], PLAYER['name'])  # mapped back in code
        self.assertEqual(result['records'][0]['source_text'], f"{PLAYER['name']} must run 20 curls by Friday.")

    def test_private_mode_blocks_every_ai_call(self):
        security.set_private_mode(True)
        with patch.object(aivana, '_send', side_effect=AssertionError('no request may be made')):
            with self.assertRaises(aivana.AivanaError) as ctx:
                aivana.open_request('generate', {'prompt': 'hi'})
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('Private mode', str(ctx.exception))


class HeaderTests(unittest.TestCase):
    def test_security_headers_and_local_only_cors(self):
        import importlib.util
        if not all(importlib.util.find_spec(x) for x in ('fastapi', 'httpx')):
            self.skipTest('fastapi/httpx not installed')
        from fastapi.testclient import TestClient
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ, {'COACH_DB_PATH': os.path.join(d, 'h.sqlite3'), 'COACH_ENV_FILE': os.path.join(d, 'absent.env')}):
                from backend import main
            with TestClient(main.app) as client:
                r = client.get('/api/health')
                self.assertEqual(r.headers['X-Content-Type-Options'], 'nosniff')
                self.assertEqual(r.headers['X-Frame-Options'], 'DENY')
                self.assertEqual(r.headers['Cache-Control'], 'no-store')
                self.assertNotIn('key', json.dumps(r.json()).replace('aivana_configured', ''))
                evil = client.options('/api/health', headers={'Origin': 'https://evil.example', 'Access-Control-Request-Method': 'GET'})
                self.assertNotEqual(evil.headers.get('access-control-allow-origin'), 'https://evil.example')
                ok = client.options('/api/health', headers={'Origin': 'http://127.0.0.1:5174', 'Access-Control-Request-Method': 'GET'})
                self.assertEqual(ok.headers.get('access-control-allow-origin'), 'http://127.0.0.1:5174')


if __name__ == '__main__':
    unittest.main()
