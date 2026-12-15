"""The chat/call WebSocket (/api/chat/ws), signed in with the Django session cookie."""
import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from . import service
from .live import calls, group_of

ORIGINS = {'http://127.0.0.1:5175', 'http://localhost:5175', 'http://127.0.0.1:5174', 'http://localhost:5174'}


def origin_allowed(origin, host):
    """The local Vite pages, or the page served by this same server (hosted: https://<host> opening wss://<host>)."""
    from urllib.parse import urlsplit
    from django.conf import settings
    if origin in ORIGINS:
        return True
    parts = urlsplit(origin)
    return bool(host) and parts.netloc == host and parts.scheme in ('http', 'https') and (
        parts.hostname in settings.ALLOWED_HOSTS or any(h.startswith('.') and parts.hostname.endswith(h) for h in settings.ALLOWED_HOSTS))


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        from accounts import sandbox
        if sandbox.enabled():
            # Visitors' copies share user ids, so live pushes could cross between them: the page polls instead.
            await self.close(code=4409)
            return
        headers = dict(self.scope.get('headers') or [])
        origin = headers.get(b'origin', b'').decode('latin-1')
        user = self.scope.get('user')
        if origin and not origin_allowed(origin, headers.get(b'host', b'').decode('latin-1')):
            await self.close(code=4403)   # only the app itself may open the socket
            return
        if user is None or not user.is_authenticated or not user.is_active:
            await self.close(code=4401)   # not signed in
            return
        chat_id = dict(pair.split('=', 1) for pair in self.scope.get('query_string', b'').decode().split('&') if '=' in pair).get('chat_id')
        if chat_id is not None and not (chat_id.isdigit() and await database_sync_to_async(service.is_member)(int(chat_id), user.id)):
            await self.close(code=4403)   # members only
            return
        self.user = user
        await self.channel_layer.group_add(group_of(user.id), self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        user = getattr(self, 'user', None)
        if user is not None:
            await self.channel_layer.group_discard(group_of(user.id), self.channel_name)
            await calls.leave_all(user)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data or text_data == 'ping':
            return
        try:
            msg = json.loads(text_data)
        except ValueError:
            await self.send(json.dumps({'type': 'call.error', 'message': 'Unreadable call message.'}))
            return
        await calls.handle(self.user, lambda payload: self.send(json.dumps(payload)), msg if isinstance(msg, dict) else {})

    async def push(self, event):
        await self.send(json.dumps(event['payload']))
