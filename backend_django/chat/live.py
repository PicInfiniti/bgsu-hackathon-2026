"""Live updates and calls over Django Channels.

- Every signed-in socket joins a private group "user-<id>". The server only pushes "chat N changed" pings
  to the members of chat N; the text itself is always fetched over the membership-checked HTTP routes.
- Calls: the server only relays the WebRTC handshake between members. Audio/video goes browser to browser,
  encrypted (DTLS-SRTP), never recorded, never sent to AI. Ported from backend/chat_routes.py (Calls).
"""
import asyncio
import time

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.layers import get_channel_layer

from . import service

MAX_CALL = 6          # a browser-to-browser mesh; bigger calls need a video server (planned: Jitsi)
RING_SECONDS = 30


def group_of(user_id):
    return f'user-{user_id}'


async def push(user_ids, payload):
    layer = get_channel_layer()
    for uid in set(user_ids):
        await layer.group_send(group_of(uid), {'type': 'push', 'payload': payload})


def ping_members(chat_id, members=None):
    """From normal (sync) views: tell the chat's members to refresh it."""
    async_to_sync(push)(members if members is not None else service.member_ids(chat_id), {'type': 'chat', 'chat_id': chat_id})


def call_line(kind, seconds):
    label = 'Video call' if kind == 'video' else 'Voice call'
    minutes = round(seconds / 60)
    return f'{label} · {minutes} min' if minutes >= 1 else f'{label} · under 1 min'


class Calls:
    """Live calls, kept in memory only (one server; Redis would be needed for several). Members only, coaches included."""

    def __init__(self):
        self.live = {}

    def public(self, chat_id):
        call = self.live.get(chat_id)
        if not call:
            return None
        return {'kind': call['kind'], 'started_by': call['started_by'], 'participants': sorted(call['participants']), 'answered': call['answered']}

    async def handle(self, user, reply, msg):
        try:
            chat_id = int(msg.get('chat_id'))
            kind = str(msg.get('type'))
        except (ValueError, TypeError, AttributeError):
            await reply({'type': 'call.error', 'message': 'Unreadable call message.'})
            return
        if not await database_sync_to_async(service.is_member)(chat_id, user.id):
            await reply({'type': 'call.error', 'message': 'You are not in this chat.'})
            return
        members = await database_sync_to_async(service.member_ids)(chat_id)
        call = self.live.get(chat_id)
        if kind == 'call.start':
            from accounts import demo
            if demo.on():
                await reply({'type': 'call.error', 'message': demo.CALLS_OFF})
                return
            if call:
                await reply({'type': 'call.error', 'message': 'A call is already going on in this chat. Join it instead.'})
                return
            if len(members) > MAX_CALL:
                await reply({'type': 'call.error', 'message': f'Group calls over {MAX_CALL} need a video server (planned: Jitsi).'})
                return
            media = 'video' if msg.get('media') == 'video' else 'voice'
            title = (await database_sync_to_async(service.summary)(user, chat_id))['title']
            self.live[chat_id] = call = {'kind': media, 'started_by': user.id, 'started_at': time.monotonic(), 'participants': {user.id},
                                         'declined': set(), 'answered': False, 'caller': user.name or 'Someone'}
            group = len(members) > 2
            await push([m for m in members if m != user.id], {'type': 'call.ring', 'chat_id': chat_id, 'media': media, 'caller': call['caller'],
                                                              'chat_title': title if group else None, 'group': group})
            await push([user.id], {'type': 'call.started', 'chat_id': chat_id, 'media': media})
            await push(members, {'type': 'chat', 'chat_id': chat_id})
            asyncio.get_running_loop().create_task(self._ring_timeout(chat_id, call))
            return
        if not call:
            await reply({'type': 'call.error', 'message': 'There is no call going on in this chat.'})
            return
        if kind == 'call.accept':
            if user.id in call['participants']:
                return
            if len(call['participants']) >= MAX_CALL:
                await reply({'type': 'call.error', 'message': f'This call is full ({MAX_CALL} people).'})
                return
            existing = sorted(call['participants'])
            call['participants'].add(user.id)
            call['answered'] = True
            await push(members, {'type': 'call.joined', 'chat_id': chat_id, 'user_id': user.id, 'name': user.name or 'Someone',
                                 'participants': sorted(call['participants']), 'existing': existing, 'media': call['kind']})
            await push(members, {'type': 'chat', 'chat_id': chat_id})
        elif kind == 'call.decline':
            call['declined'].add(user.id)
            await push(sorted(call['participants']), {'type': 'call.declined', 'chat_id': chat_id, 'name': user.name or 'Someone'})
            if not call['answered'] and set(members) - {call['started_by']} <= call['declined']:
                await self._end(chat_id, call, f"{'Video' if call['kind'] == 'video' else 'Voice'} call · declined")
        elif kind == 'call.signal':
            to = msg.get('to')
            if user.id not in call['participants'] or to not in call['participants']:
                await reply({'type': 'call.error', 'message': 'Join the call first.'})
                return
            await push([to], {'type': 'call.signal', 'chat_id': chat_id, 'from': user.id, 'data': msg.get('data')})
        elif kind == 'call.leave':
            await self.leave(user, chat_id)
        else:
            await reply({'type': 'call.error', 'message': 'Unknown call message.'})

    async def leave(self, user, chat_id):
        call = self.live.get(chat_id)
        if not call or user.id not in call['participants']:
            return
        if not call['answered'] and user.id == call['started_by']:
            await self._end(chat_id, call, f"Cancelled {'video' if call['kind'] == 'video' else 'voice'} call")
            return
        call['participants'].discard(user.id)
        members = await database_sync_to_async(service.member_ids)(chat_id)
        await push(members, {'type': 'call.left', 'chat_id': chat_id, 'user_id': user.id, 'participants': sorted(call['participants'])})
        if len(call['participants']) <= 1:
            await self._end(chat_id, call, call_line(call['kind'], time.monotonic() - call['started_at']))

    async def leave_all(self, user):
        for chat_id, call in list(self.live.items()):
            if user.id in call['participants']:
                await self.leave(user, chat_id)

    async def _ring_timeout(self, chat_id, call):
        await asyncio.sleep(RING_SECONDS)
        if self.live.get(chat_id) is call and not call['answered']:
            await self._end(chat_id, call, f"Missed {'video' if call['kind'] == 'video' else 'voice'} call")

    async def _end(self, chat_id, call, line):
        if self.live.get(chat_id) is not call:
            return
        del self.live[chat_id]
        await database_sync_to_async(service.system_line)(chat_id, call['started_by'], line)
        members = await database_sync_to_async(service.member_ids)(chat_id)
        await push(members, {'type': 'call.ended', 'chat_id': chat_id, 'line': line})
        await push(members, {'type': 'chat', 'chat_id': chat_id})


calls = Calls()
