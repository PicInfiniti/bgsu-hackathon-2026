"""Voice/video call signaling: members only (coaches too), ring, decline, missed, join, and the chat lines."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import chat_routes
from backend.auth import DEMO_PASSWORD
from tests.test_auth import build


class CallTests(unittest.TestCase):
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
        self.assertEqual(c.post('/api/auth/login', json={'email': f'{who}.demo@bgsu.edu', 'password': DEMO_PASSWORD}).status_code, 200)
        return c

    def sockets(self, *clients):
        """All sockets on ONE test client (one event loop, like the real server), each with its own sign-in cookie."""
        if not getattr(self, 'base', None):
            self.base = TestClient(self.app).__enter__()  # one portal = one event loop for every socket
            self.addCleanup(self.base.__exit__, None, None, None)
        return [self.base.websocket_connect('/api/chat/ws', headers={'cookie': f"ff_session={c.cookies.get('ff_session')}"}) for c in clients]

    def next_of(self, ws, kind):
        for _ in range(10):
            msg = ws.receive_json()
            if msg['type'] == kind:
                return msg
        self.fail(f'no {kind}')

    def lines(self, client, chat_id):
        return [m['text'] for m in client.get(f'/api/chat/chats/{chat_id}/messages').json() if m['system']]

    def test_non_members_cannot_ring_join_or_signal_coach_included(self):
        jordan, taylor, coach = self.client('jordan'), self.client('taylor'), self.client('coach')
        direct = jordan.post('/api/chat/direct', json={'user_id': self.ids['taylor']}).json()
        with self.sockets(coach)[0] as cws, self.sockets(jordan)[0] as jws:
            cws.send_text(json.dumps({'type': 'call.start', 'chat_id': direct['id'], 'media': 'video'}))
            self.assertEqual(self.next_of(cws, 'call.error')['message'], 'You are not in this chat.')
            jws.send_text(json.dumps({'type': 'call.start', 'chat_id': direct['id'], 'media': 'voice'}))
            self.next_of(jws, 'call.started')
            for kind in ('call.accept', 'call.signal'):
                cws.send_text(json.dumps({'type': kind, 'chat_id': direct['id'], 'to': self.ids['jordan'], 'data': {}}))
                self.assertEqual(self.next_of(cws, 'call.error')['message'], 'You are not in this chat.')
            jws.send_text(json.dumps({'type': 'call.leave', 'chat_id': direct['id']}))
            self.next_of(jws, 'call.ended')
        self.assertEqual(self.lines(jordan, direct['id']), ['Cancelled voice call'])
        with self.assertRaises(Exception):  # signaling needs a signed-in account
            with TestClient(self.app).websocket_connect('/api/chat/ws') as ws:
                ws.receive_text()

    def test_ring_decline_then_accept_signal_and_hang_up(self):
        coach, jordan = self.client('coach'), self.client('jordan')
        direct = coach.post('/api/chat/direct', json={'user_id': self.ids['jordan']}).json()
        with self.sockets(coach)[0] as cws, self.sockets(jordan)[0] as jws:
            cws.send_text(json.dumps({'type': 'call.start', 'chat_id': direct['id'], 'media': 'video'}))
            ring = self.next_of(jws, 'call.ring')
            self.assertEqual((ring['caller'], ring['media']), ('Demo Coach', 'video'))
            jws.send_text(json.dumps({'type': 'call.decline', 'chat_id': direct['id']}))
            self.assertEqual(self.next_of(cws, 'call.declined')['name'], 'Jordan Ellis')
            self.next_of(cws, 'call.ended')
            cws.send_text(json.dumps({'type': 'call.start', 'chat_id': direct['id'], 'media': 'video'}))
            self.next_of(jws, 'call.ring')
            self.assertEqual(coach.get('/api/chat/chats').json()[0]['call']['kind'], 'video')  # "Call in progress"
            jws.send_text(json.dumps({'type': 'call.accept', 'chat_id': direct['id']}))
            joined = self.next_of(cws, 'call.joined')
            self.assertEqual(joined['existing'], [self.ids['coach']])
            jws.send_text(json.dumps({'type': 'call.signal', 'chat_id': direct['id'], 'to': self.ids['coach'], 'data': {'sdp': 'offer'}}))
            signal = self.next_of(cws, 'call.signal')
            self.assertEqual((signal['from'], signal['data']), (self.ids['jordan'], {'sdp': 'offer'}))
            jws.send_text(json.dumps({'type': 'call.leave', 'chat_id': direct['id']}))
            self.next_of(cws, 'call.ended')
        self.assertEqual(self.lines(coach, direct['id']), ['Video call · declined', 'Video call · under 1 min'])
        # a call line is nobody's message: it can't be deleted
        line = coach.get(f"/api/chat/chats/{direct['id']}/messages").json()[0]
        self.assertEqual(coach.delete(f"/api/chat/messages/{line['id']}").status_code, 403)

    def test_no_answer_becomes_a_missed_call(self):
        coach, jordan = self.client('coach'), self.client('jordan')
        direct = coach.post('/api/chat/direct', json={'user_id': self.ids['jordan']}).json()
        with patch.object(chat_routes, 'RING_SECONDS', 0.2):
            with self.sockets(coach)[0] as cws:
                cws.send_text(json.dumps({'type': 'call.start', 'chat_id': direct['id'], 'media': 'voice'}))
                self.assertEqual(self.next_of(cws, 'call.ended')['line'], 'Missed voice call')
        self.assertEqual(self.lines(jordan, direct['id']), ['Missed voice call'])

    def test_group_calls_are_limited_to_six(self):
        coach = self.client('coach')
        for i in range(6):
            self.accounts.create_user(f'extra{i}@bgsu.edu', 'a-long-password', 'player', None, f'Extra {i}')
        everyone = [a['id'] for a in self.accounts.accounts() if a['id'] != self.ids['coach']]
        group = coach.post('/api/chat/groups', json={'name': 'Big group', 'member_ids': everyone}).json()
        with self.sockets(coach)[0] as cws:
            cws.send_text(json.dumps({'type': 'call.start', 'chat_id': group['id'], 'media': 'video'}))
            self.assertIn('need a video server', self.next_of(cws, 'call.error')['message'])


if __name__ == '__main__':
    unittest.main()
