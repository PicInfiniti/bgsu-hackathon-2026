"""Chat: members-only, coaches included; delete, block, report; encrypted; never in an AI payload."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend import auth_routes, chat_routes, security, strategy
from backend.auth import DEMO_PASSWORD
from backend.chat import seed_demo
from tests.test_auth import ROSTER, build


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'COACH_AUTH_DISABLED': '0'})
        self.env.start()
        self.dir = tempfile.TemporaryDirectory()
        self.app, self.accounts, self.store, self.film = build(self.dir.name)
        self.chat = chat_routes.install(self.app, self.accounts, self.store, self.film)
        self.ids = {a['email'].split('.')[0]: a['id'] for a in self.accounts.accounts()}

    def tearDown(self):
        self.env.stop()
        self.dir.cleanup()

    def client(self, who):
        c = TestClient(self.app)
        r = c.post('/api/auth/login', json={'email': f'{who}.demo@bgsu.edu', 'password': DEMO_PASSWORD})
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def test_only_members_list_read_send_or_listen_coach_included(self):
        jordan, taylor, coach = self.client('jordan'), self.client('taylor'), self.client('coach')
        group = jordan.post('/api/chat/groups', json={'name': 'Players only', 'member_ids': [self.ids['taylor']]}).json()
        self.assertEqual(jordan.post(f"/api/chat/chats/{group['id']}/messages", json={'text': 'Players-only plan'}).status_code, 201)
        self.assertEqual([c['title'] for c in taylor.get('/api/chat/chats').json()], ['Players only'])
        self.assertEqual(coach.get('/api/chat/chats').json(), [])  # the coach is not a member
        for method, path, body in [('get', f"/api/chat/chats/{group['id']}", None), ('get', f"/api/chat/chats/{group['id']}/messages", None),
                                   ('post', f"/api/chat/chats/{group['id']}/messages", {'text': 'hi'}), ('patch', f"/api/chat/chats/{group['id']}", {'name': 'x'})]:
            r = getattr(coach, method)(path, **({'json': body} if body is not None else {}))
            self.assertEqual(r.status_code, 403, path)
        with self.assertRaises(WebSocketDisconnect):
            with coach.websocket_connect(f"/api/chat/ws?chat_id={group['id']}") as ws:
                ws.receive_text()
        with self.assertRaises(WebSocketDisconnect):
            with TestClient(self.app).websocket_connect('/api/chat/ws') as ws:  # not signed in
                ws.receive_text()
        # members get a live ping, then read the text over HTTP
        with taylor.websocket_connect(f"/api/chat/ws?chat_id={group['id']}") as ws:
            jordan.post(f"/api/chat/chats/{group['id']}/messages", json={'text': 'Second message'})
            self.assertEqual(ws.receive_json(), {'type': 'chat', 'chat_id': group['id']})
        self.assertEqual([m['text'] for m in taylor.get(f"/api/chat/chats/{group['id']}/messages").json()], ['Players-only plan', 'Second message'])
        self.assertEqual(self.client('coach').get(f"/api/chat/chats/{group['id']}/messages").status_code, 403)

    def test_groups_rename_add_leave_and_new_members_do_not_see_old_history(self):
        coach, jordan, taylor = self.client('coach'), self.client('jordan'), self.client('taylor')
        group = coach.post('/api/chat/groups', json={'name': 'WR', 'member_ids': [self.ids['jordan']]}).json()
        coach.post(f"/api/chat/chats/{group['id']}/messages", json={'text': 'Before Taylor joined'})
        self.assertEqual(jordan.patch(f"/api/chat/chats/{group['id']}", json={'name': 'Mine'}).status_code, 403)  # only the owner
        self.assertEqual(coach.patch(f"/api/chat/chats/{group['id']}", json={'name': 'Wide Receivers'}).json()['title'], 'Wide Receivers')
        coach.post(f"/api/chat/chats/{group['id']}/members", json={'member_ids': [self.ids['taylor']]})
        coach.post(f"/api/chat/chats/{group['id']}/messages", json={'text': 'Welcome Taylor'})
        self.assertEqual([m['text'] for m in taylor.get(f"/api/chat/chats/{group['id']}/messages").json()], ['Welcome Taylor'])
        self.assertEqual(jordan.delete(f"/api/chat/chats/{group['id']}/members/{self.ids['jordan']}").status_code, 204)  # leave
        self.assertEqual(jordan.get(f"/api/chat/chats/{group['id']}/messages").status_code, 403)
        unread = taylor.get('/api/chat/chats').json()[0]
        self.assertEqual(unread['unread'], 0)

    def test_delete_block_and_report(self):
        coach, jordan, taylor = self.client('coach'), self.client('jordan'), self.client('taylor')
        direct = jordan.post('/api/chat/direct', json={'user_id': self.ids['taylor']}).json()
        msg = jordan.post(f"/api/chat/chats/{direct['id']}/messages", json={'text': 'Oops, wrong chat'}).json()
        self.assertEqual(taylor.delete(f"/api/chat/messages/{msg['id']}").status_code, 403)  # only your own
        self.assertEqual(jordan.delete(f"/api/chat/messages/{msg['id']}").status_code, 204)
        shown = taylor.get(f"/api/chat/chats/{direct['id']}/messages").json()[0]
        self.assertEqual((shown['deleted'], shown['text']), (True, None))
        bad = jordan.post(f"/api/chat/chats/{direct['id']}/messages", json={'text': 'Rude message'}).json()
        self.assertEqual(taylor.post(f"/api/chat/messages/{bad['id']}/report", json={'reason': 'Not ok'}).status_code, 201)
        reports = coach.get('/api/team/chat-reports').json()
        self.assertEqual([(r['text'], r['reason']) for r in reports], [('Rude message', 'Not ok')])
        self.assertEqual(jordan.get('/api/team/chat-reports').status_code, 403)
        taylor.post(f"/api/chat/block/{self.ids['jordan']}", json={})
        self.assertEqual(jordan.post(f"/api/chat/chats/{direct['id']}/messages", json={'text': 'hello?'}).status_code, 403)
        self.assertEqual(taylor.post(f"/api/chat/chats/{direct['id']}/messages", json={'text': 'hi'}).status_code, 403)  # both ways
        self.assertEqual(jordan.post('/api/chat/direct', json={'user_id': self.ids['taylor']}).status_code, 403)

    def test_sharing_a_board_obeys_share_rules(self):
        from tests.test_strategy import sample
        board = strategy.save_board(self.store, sample())
        coach, jordan = self.client('coach'), self.client('jordan')
        direct = coach.post('/api/chat/direct', json={'user_id': self.ids['jordan']}).json()
        self.assertEqual(jordan.post(f"/api/chat/chats/{direct['id']}/messages", json={'attachment': {'kind': 'strategy', 'id': board['id']}}).status_code, 403)
        sent = coach.post(f"/api/chat/chats/{direct['id']}/messages", json={'text': 'Study this', 'attachment': {'kind': 'strategy', 'id': board['id']}})
        self.assertEqual(sent.status_code, 201)
        card = jordan.get(f"/api/chat/chats/{direct['id']}/messages").json()[0]['attachment']
        self.assertEqual(card['title'], board['title'])
        self.assertEqual(jordan.get(f"/api/me/strategy/{board['id']}").status_code, 404)  # the card doesn't open it unless shared

    def test_messages_are_encrypted_at_rest_and_seeded_demo_chats(self):
        from cryptography.fernet import Fernet
        with patch.dict(os.environ, {'DATA_ENCRYPTION_KEY': Fernet.generate_key().decode()}):
            self.assertEqual(seed_demo(self.chat, self.accounts), 2)
            jordan = self.client('jordan')
            titles = sorted(c['title'] for c in jordan.get('/api/chat/chats').json())
            self.assertEqual(titles, ['Demo Coach', 'Wide Receivers'])
            raw = (Path(self.dir.name) / 'auth.sqlite3').read_bytes()
            self.assertNotIn(b'Bring your notebooks', raw)
            self.assertNotIn(b'Wide Receivers', raw)
        self.assertEqual(seed_demo(self.chat, self.accounts), 0)  # only once

    def test_no_chat_text_reaches_an_aivana_payload(self):
        from backend import aivana
        from backend.notebook_routes import register
        from backend.notebook import Notebook
        coach = self.client('coach')
        direct = coach.post('/api/chat/direct', json={'user_id': self.ids['jordan']}).json()
        coach.post(f"/api/chat/chats/{direct['id']}/messages", json={'text': 'SECRET-CHAT-TEXT about Jordan'})
        from backend.core import DEMO, validate_meeting
        from backend.extraction import enrich_demo
        sample = DEMO['samples'][0]
        meeting = validate_meeting(sample)
        self.store.save({**meeting, 'approved': True, 'items': enrich_demo(sample['items'], meeting, [p for p in DEMO['players'] if p['id'] in meeting['attendees']])})
        who = next(p['name'] for p in DEMO['players'] if p['id'] == meeting['attendees'][0])
        register(self.app, self.store, Notebook(Path(self.dir.name) / 'auth.sqlite3'), film_room=self.film)
        sent = []

        def fake_send(endpoint, body):
            sent.append(json.dumps(body))
            raise aivana.AivanaError('stopped in test', 503)
        security.set_private_mode(False)
        try:
            with patch.object(aivana, '_send', side_effect=fake_send), patch.dict(os.environ, {'AIVANA_API_KEY': 'test-only'}):
                for question in (f'What should I do next with {who}?', f'Summarize what I told {who}', 'What did I say in chat?'):
                    coach.post('/api/assistant/message', json={'message': question, 'page': 'home', 'context': {}, 'history': [], 'mode': 'live'})
        finally:
            security.set_private_mode(True)
        self.assertTrue(sent)  # Aivana really was asked (and stopped by the fake)
        self.assertFalse(any('SECRET-CHAT-TEXT' in s for s in sent))


if __name__ == '__main__':
    unittest.main()
