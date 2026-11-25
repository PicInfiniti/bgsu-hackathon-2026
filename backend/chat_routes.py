"""Chat API (/api/chat/...) and the live-update WebSocket (/api/chat/ws).

Every route needs a signed-in account and checks chat membership in backend/chat.py.
The WebSocket only carries "something changed in chat N" pings, sent to that chat's members;
the text itself is always fetched over the normal, membership-checked HTTP route.
Nothing here logs message text or sends it to Aivana.
"""
import asyncio

from fastapi import HTTPException, Request, WebSocket, WebSocketDisconnect

from . import strategy
from .auth import COOKIE
from .chat import Chat, ChatError

ORIGINS = {'http://127.0.0.1:5174', 'http://localhost:5174'}


class Hub:
    """Open sockets per user id."""

    def __init__(self):
        self.sockets = {}

    def add(self, user_id, ws):
        self.sockets.setdefault(user_id, set()).add(ws)

    def drop(self, user_id, ws):
        self.sockets.get(user_id, set()).discard(ws)

    async def notify(self, user_ids, payload):
        for uid in set(user_ids):
            for ws in list(self.sockets.get(uid, ())):
                try:
                    await ws.send_json(payload)
                except Exception:  # noqa: BLE001 - a closed socket is simply dropped
                    self.drop(uid, ws)


def install(app, accounts, store, film_room):
    chat = Chat(accounts)
    hub = Hub()

    def user_of(request):
        user = request.state.user
        if user is None:
            raise HTTPException(401, 'Please sign in.')
        return user

    def run(fn):
        try:
            return fn()
        except ChatError as error:
            raise HTTPException(error.status, str(error)) from None

    def attachment_for(user, raw):
        """A film or strategy board the sender can open: coaches any; players only what is shared with them."""
        if raw in (None, {}):
            return None
        if not isinstance(raw, dict) or raw.get('kind') not in ('film', 'strategy'):
            raise HTTPException(422, 'Share a film or a strategy board.')
        item_id = str(raw.get('id'))
        if user['role'] != 'coach' and item_id not in accounts.shared_with(raw['kind'], user['player_id']):
            raise HTTPException(403, 'You can only share film or boards you can open.')
        if raw['kind'] == 'film':
            film = next((f for f in film_room.list_films() if str(f['id']) == item_id), None)
            title = film and film['title']
        else:
            board = next((b for b in strategy.list_boards(store) if b['id'] == item_id), None)
            title = board and board['title']
        if not title:
            raise HTTPException(404, 'That item no longer exists.')
        return {'kind': raw['kind'], 'id': item_id, 'title': title}

    async def ping(chat_id, members=None):
        await hub.notify(members if members is not None else chat.member_ids(chat_id), {'type': 'chat', 'chat_id': chat_id})

    @app.get('/api/chat/people')
    def people(request: Request):
        return chat.people(user_of(request))

    @app.get('/api/chat/chats')
    def chats(request: Request):
        return chat.chats(user_of(request))

    @app.get('/api/chat/unread')
    def unread(request: Request):
        return {'unread': sum(c['unread'] for c in chat.chats(user_of(request)))}

    @app.post('/api/chat/direct', status_code=201)
    async def direct(body: dict, request: Request):
        me = user_of(request)
        result = run(lambda: chat.open_direct(me, body.get('user_id')))
        await ping(result['id'])
        return result

    @app.post('/api/chat/groups', status_code=201)
    async def group(body: dict, request: Request):
        me = user_of(request)
        result = run(lambda: chat.create_group(me, body.get('name'), body.get('member_ids')))
        await ping(result['id'])
        return result

    @app.get('/api/chat/chats/{chat_id}')
    def one(chat_id: int, request: Request):
        me = user_of(request)
        return run(lambda: chat.summary(me, chat_id))

    @app.patch('/api/chat/chats/{chat_id}')
    async def rename(chat_id: int, body: dict, request: Request):
        me = user_of(request)
        result = run(lambda: chat.rename(me, chat_id, body.get('name')))
        await ping(chat_id)
        return result

    @app.post('/api/chat/chats/{chat_id}/members')
    async def add(chat_id: int, body: dict, request: Request):
        me = user_of(request)
        result = run(lambda: chat.add_members(me, chat_id, body.get('member_ids')))
        await ping(chat_id)
        return result

    @app.delete('/api/chat/chats/{chat_id}/members/{user_id}', status_code=204)
    async def remove(chat_id: int, user_id: int, request: Request):
        me = user_of(request)
        before = chat.member_ids(chat_id) if chat.is_member(chat_id, me['id']) else []
        run(lambda: chat.remove_member(me, chat_id, user_id))
        await ping(chat_id, before)

    @app.get('/api/chat/chats/{chat_id}/messages')
    def messages(chat_id: int, request: Request, after: int = 0):
        me = user_of(request)
        return run(lambda: chat.messages(me, chat_id, after))

    @app.post('/api/chat/chats/{chat_id}/messages', status_code=201)
    async def send(chat_id: int, body: dict, request: Request):
        me = user_of(request)
        if not chat.is_member(chat_id, me['id']):
            raise HTTPException(403, 'You are not in this chat.')
        att = attachment_for(me, body.get('attachment'))
        message_id = run(lambda: chat.send(me, chat_id, body.get('text'), att))
        await ping(chat_id)
        return {'id': message_id}

    @app.delete('/api/chat/messages/{message_id}', status_code=204)
    async def delete(message_id: int, request: Request):
        me = user_of(request)
        run(lambda: chat.delete(me, message_id))
        with accounts.connect() as db:
            row = db.execute('SELECT chat_id FROM chat_messages WHERE id = ?', (message_id,)).fetchone()
        if row:
            await ping(row[0])

    @app.post('/api/chat/messages/{message_id}/report', status_code=201)
    def report(message_id: int, body: dict, request: Request):
        me = user_of(request)
        run(lambda: chat.report(me, message_id, body.get('reason') or ''))
        return {'ok': True}

    @app.post('/api/chat/block/{user_id}')
    def block(user_id: int, body: dict, request: Request):
        me = user_of(request)
        run(lambda: chat.block(me, user_id, body.get('blocked', True) is not False))
        return {'blocked': body.get('blocked', True) is not False}

    @app.get('/api/chat/shareable')
    def shareable(request: Request):
        """Film and boards this person may share into a chat."""
        me = user_of(request)
        films = [{'kind': 'film', 'id': str(f['id']), 'title': f['title']} for f in film_room.list_films()]
        boards = [{'kind': 'strategy', 'id': b['id'], 'title': b['title']} for b in strategy.list_boards(store)]
        if me['role'] != 'coach':
            films = [f for f in films if f['id'] in accounts.shared_with('film', me['player_id'])]
            boards = [b for b in boards if b['id'] in accounts.shared_with('strategy', me['player_id'])]
        return films + boards

    # Coach review page: only messages someone reported.
    @app.get('/api/team/chat-reports')
    def reports(request: Request):
        me = user_of(request)
        if me['role'] != 'coach':
            raise HTTPException(403, 'Coaches only.')
        return chat.reports(me)

    @app.post('/api/team/chat-reports/{report_id}/resolve')
    def resolve(report_id: int, request: Request):
        if user_of(request)['role'] != 'coach':
            raise HTTPException(403, 'Coaches only.')
        chat.resolve_report(report_id)
        return {'ok': True}

    @app.websocket('/api/chat/ws')
    async def socket(ws: WebSocket):
        origin = ws.headers.get('origin')
        if origin and origin not in ORIGINS:  # only the app itself may open the socket
            await ws.close(code=4403)
            return
        user = accounts.user_for(ws.cookies.get(COOKIE))
        if user is None:
            await ws.close(code=4401)  # not signed in
            return
        chat_id = ws.query_params.get('chat_id')
        if chat_id is not None and not (chat_id.isdigit() and chat.is_member(int(chat_id), user['id'])):
            await ws.close(code=4403)  # members only
            return
        await ws.accept()
        hub.add(user['id'], ws)
        try:
            while True:
                await asyncio.wait_for(ws.receive_text(), timeout=300)  # clients send "ping" now and then
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError):
            pass
        finally:
            hub.drop(user['id'], ws)

    return chat
