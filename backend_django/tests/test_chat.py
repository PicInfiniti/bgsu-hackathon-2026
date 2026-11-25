"""Chat and calls on Django + Channels, ported from tests/test_chat.py and tests/test_calls.py:
members only (coaches included), delete, block, report, encrypted at rest, ring / decline / accept / missed / join, max 6."""
import json
import os
from unittest.mock import patch

import pytest
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.db import connection
from django.test import Client

from accounts.models import User
from chat import live

pytestmark = pytest.mark.django_db(transaction=True)
PW = settings.DEMO_PASSWORD


def signed_in(who):
    c = Client()
    assert c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': PW}), content_type='application/json').status_code == 200
    return c


def ids():
    return {u.email.split('.')[0]: u.id for u in User.objects.all()}


def post(c, url, body):
    return c.post(url, json.dumps(body), content_type='application/json')


def socket(client, query=''):
    from falcon.asgi import application
    cookie = f"ff_session={client.cookies['ff_session'].value}" if client and 'ff_session' in client.cookies else ''
    return WebsocketCommunicator(application, f'/api/chat/ws{query}', headers=[(b'cookie', cookie.encode()), (b'origin', b'http://127.0.0.1:5175')])


def test_only_members_list_read_send_or_listen_coach_included():
    jordan, taylor, coach = signed_in('jordan'), signed_in('taylor'), signed_in('coach')
    who = ids()
    group = post(jordan, '/api/chat/groups', {'name': 'Players only', 'member_ids': [who['taylor']]}).json()
    assert post(jordan, f"/api/chat/chats/{group['id']}/messages", {'text': 'Players-only plan'}).status_code == 201
    assert [c['title'] for c in taylor.get('/api/chat/chats').json()] == ['Players only']
    assert coach.get('/api/chat/chats').json() == []
    for method, path, body in [('get', f"/api/chat/chats/{group['id']}", None), ('get', f"/api/chat/chats/{group['id']}/messages", None),
                               ('post', f"/api/chat/chats/{group['id']}/messages", {'text': 'hi'}), ('patch', f"/api/chat/chats/{group['id']}", {'name': 'x'})]:
        r = getattr(coach, method)(path, json.dumps(body), content_type='application/json') if body is not None else getattr(coach, method)(path)
        assert r.status_code == 403, path
    assert Client().get('/api/chat/chats').status_code == 401

    async def sockets():
        ws = socket(coach, f"?chat_id={group['id']}")
        refused, _ = await ws.connect()
        anon = socket(None)
        anon_ok, _ = await anon.connect()
        member = socket(taylor)
        ok, _ = await member.connect()
        await member.disconnect()
        return refused, anon_ok, ok
    refused, anon_ok, ok = async_to_sync(sockets)()
    assert (refused, anon_ok, ok) == (False, False, True)
    assert [m['text'] for m in taylor.get(f"/api/chat/chats/{group['id']}/messages").json()] == ['Players-only plan']


def test_groups_rename_add_leave_and_new_members_do_not_see_old_history():
    coach, jordan, taylor = signed_in('coach'), signed_in('jordan'), signed_in('taylor')
    who = ids()
    group = post(coach, '/api/chat/groups', {'name': 'WR', 'member_ids': [who['jordan']]}).json()
    post(coach, f"/api/chat/chats/{group['id']}/messages", {'text': 'Before Taylor joined'})
    assert jordan.patch(f"/api/chat/chats/{group['id']}", json.dumps({'name': 'Mine'}), content_type='application/json').status_code == 403
    assert coach.patch(f"/api/chat/chats/{group['id']}", json.dumps({'name': 'Wide Receivers'}), content_type='application/json').json()['title'] == 'Wide Receivers'
    post(coach, f"/api/chat/chats/{group['id']}/members", {'member_ids': [who['taylor']]})
    post(coach, f"/api/chat/chats/{group['id']}/messages", {'text': 'Welcome Taylor'})
    assert [m['text'] for m in taylor.get(f"/api/chat/chats/{group['id']}/messages").json()] == ['Welcome Taylor']
    assert jordan.delete(f"/api/chat/chats/{group['id']}/members/{who['jordan']}").status_code == 204
    assert jordan.get(f"/api/chat/chats/{group['id']}/messages").status_code == 403
    assert taylor.get('/api/chat/chats').json()[0]['unread'] == 0


def test_delete_block_and_report():
    coach, jordan, taylor = signed_in('coach'), signed_in('jordan'), signed_in('taylor')
    who = ids()
    direct = post(jordan, '/api/chat/direct', {'user_id': who['taylor']}).json()
    msg = post(jordan, f"/api/chat/chats/{direct['id']}/messages", {'text': 'Oops, wrong chat'}).json()
    assert taylor.delete(f"/api/chat/messages/{msg['id']}").status_code == 403
    assert jordan.delete(f"/api/chat/messages/{msg['id']}").status_code == 204
    shown = taylor.get(f"/api/chat/chats/{direct['id']}/messages").json()[0]
    assert (shown['deleted'], shown['text']) == (True, None)
    bad = post(jordan, f"/api/chat/chats/{direct['id']}/messages", {'text': 'Rude message'}).json()
    assert post(taylor, f"/api/chat/messages/{bad['id']}/report", {'reason': 'Not ok'}).status_code == 201
    assert [(r['text'], r['reason']) for r in coach.get('/api/team/chat-reports').json()] == [('Rude message', 'Not ok')]
    assert jordan.get('/api/team/chat-reports').status_code == 403
    post(taylor, f"/api/chat/block/{who['jordan']}", {})
    assert post(jordan, f"/api/chat/chats/{direct['id']}/messages", {'text': 'hello?'}).status_code == 403
    assert post(taylor, f"/api/chat/chats/{direct['id']}/messages", {'text': 'hi'}).status_code == 403
    assert post(jordan, '/api/chat/direct', {'user_id': who['taylor']}).status_code == 403


def test_messages_are_encrypted_at_rest_and_never_reach_aivana():
    if not os.environ.get('DATA_ENCRYPTION_KEY'):
        pytest.skip('DATA_ENCRYPTION_KEY is not set')
    if True:  # uses the configured key (the demo accounts are encrypted with it)
        coach = signed_in('coach')
        direct = post(coach, '/api/chat/direct', {'user_id': ids()['jordan']}).json()
        post(coach, f"/api/chat/chats/{direct['id']}/messages", {'text': 'SECRET-CHAT-TEXT about Jordan'})
        with connection.cursor() as cur:
            cur.execute('SELECT body FROM chat_message')
            stored = [r[0] for r in cur.fetchall()]
        assert stored and all(s.startswith('enc:v1:') and 'SECRET' not in s for s in stored)
        assert signed_in('jordan').get(f"/api/chat/chats/{direct['id']}/messages").json()[0]['text'] == 'SECRET-CHAT-TEXT about Jordan'
    import pathlib
    for name in ('aivana.py', 'aivana_notes.py', 'assistant_brain.py', 'assistant_router.py'):  # no AI code reads chat
        assert 'chat_message' not in (pathlib.Path(settings.REPO_DIR) / 'backend' / name).read_text(encoding='utf-8')


def _drain_until(ws, kind):
    async def go():
        for _ in range(12):
            msg = json.loads(await ws.receive_from(timeout=3))
            if msg['type'] == kind:
                return msg
        raise AssertionError(f'no {kind}')
    return go()


def test_calls_ring_decline_accept_signal_hang_up_and_members_only():
    coach, jordan, taylor = signed_in('coach'), signed_in('jordan'), signed_in('taylor')
    direct = post(coach, '/api/chat/direct', {'user_id': ids()['jordan']}).json()
    cid = direct['id']

    async def flow():
        c, j, t = socket(coach), socket(jordan), socket(taylor)
        for ws in (c, j, t):
            assert (await ws.connect())[0]
        await t.send_to(json.dumps({'type': 'call.start', 'chat_id': cid, 'media': 'video'}))  # Taylor isn't in this chat
        assert (await _drain_until(t, 'call.error'))['message'] == 'You are not in this chat.'
        await c.send_to(json.dumps({'type': 'call.start', 'chat_id': cid, 'media': 'video'}))
        ring = await _drain_until(j, 'call.ring')
        assert (ring['caller'], ring['media']) == ('Demo Coach', 'video')
        await j.send_to(json.dumps({'type': 'call.decline', 'chat_id': cid}))
        assert (await _drain_until(c, 'call.declined'))['name'] == 'Jordan Ellis'
        await _drain_until(c, 'call.ended')
        await c.send_to(json.dumps({'type': 'call.start', 'chat_id': cid, 'media': 'video'}))
        await _drain_until(j, 'call.ring')
        await t.send_to(json.dumps({'type': 'call.accept', 'chat_id': cid}))  # a non-member can't join
        assert (await _drain_until(t, 'call.error'))['message'] == 'You are not in this chat.'
        await j.send_to(json.dumps({'type': 'call.accept', 'chat_id': cid}))
        joined = await _drain_until(c, 'call.joined')
        await j.send_to(json.dumps({'type': 'call.signal', 'chat_id': cid, 'to': joined['existing'][0], 'data': {'sdp': 'offer'}}))
        signal = await _drain_until(c, 'call.signal')
        await j.send_to(json.dumps({'type': 'call.leave', 'chat_id': cid}))
        ended = await _drain_until(c, 'call.ended')
        for ws in (c, j, t):
            await ws.disconnect()
        return signal, ended
    signal, ended = async_to_sync(flow)()
    assert signal['data'] == {'sdp': 'offer'} and ended['line'] == 'Video call · under 1 min'
    lines = [m['text'] for m in coach.get(f'/api/chat/chats/{cid}/messages').json() if m['system']]
    assert lines == ['Video call · declined', 'Video call · under 1 min']


def test_no_answer_is_a_missed_call_and_big_groups_cannot_call():
    coach = signed_in('coach')
    direct = post(coach, '/api/chat/direct', {'user_id': ids()['jordan']}).json()
    for i in range(6):
        User.objects.create_user(f'extra{i}@bgsu.edu', 'a-long-password', 'player', None, f'Extra {i}')
    big = post(coach, '/api/chat/groups', {'name': 'Big', 'member_ids': [u.id for u in User.objects.exclude(role='coach')]}).json()

    async def flow():
        c = socket(coach)
        await c.connect()
        with patch.object(live, 'RING_SECONDS', 0.2):
            await c.send_to(json.dumps({'type': 'call.start', 'chat_id': direct['id'], 'media': 'voice'}))
            missed = await _drain_until(c, 'call.ended')
        await c.send_to(json.dumps({'type': 'call.start', 'chat_id': big['id'], 'media': 'video'}))
        too_big = await _drain_until(c, 'call.error')
        await c.disconnect()
        return missed, too_big
    missed, too_big = async_to_sync(flow)()
    assert missed['line'] == 'Missed voice call' and 'need a video server' in too_big['message']
