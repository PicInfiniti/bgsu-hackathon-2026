"""Sign-in, the player version's API (/api/me/...), and the coach's Team & invites API.

Access rules are enforced HERE, on the server (not only by hiding buttons):
- No session: only /api/health, /api/auth/* and public film-pack links (/api/pack/...) work.
- Player session: only /api/auth/* and /api/me/* (plus the video of a film shared with them). Everything else is 403.
- Coach session: everything, including /api/team/*.
Player responses are built from the player's OWN id only, and never include private/sensitive or health records.
"""
import os
import re
from datetime import date, timedelta

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse

from . import strategy
from .auth import COOKIE, SESSION_HOURS, AuthError
from .core import DEMO
from .extraction import applies_to
from .extraction_schema import SENSITIVE_TOPICS
from .notebook import expand_events

PUBLIC = ('/api/health', '/api/auth/')
PUBLIC_PREFIX = ('/api/pack/',)
PLAYER_PREFIX = ('/api/auth/', '/api/me/', '/api/me')
TEAM_EVENT_TYPES = ('game', 'practice', 'scrimmage', 'film', 'lift', 'walkthrough')
STREAM = re.compile(r'^/api/films/(\d+)/stream$')


def auth_disabled():
    """Only the automated tests turn sign-in off (COACH_AUTH_DISABLED=1)."""
    return os.environ.get('COACH_AUTH_DISABLED') == '1'


def fail(error):
    raise HTTPException(error.status, str(error)) from None


def install(app, accounts, store, notebook, film_room, roster_ids):
    @app.middleware('http')
    async def require_account(request, call_next):
        path = request.url.path
        request.state.user = accounts.user_for(request.cookies.get(COOKIE))
        if not path.startswith('/api/') or request.method == 'OPTIONS' or auth_disabled():
            return await call_next(request)
        if path in PUBLIC or path.startswith(PUBLIC[1]) or path.startswith(PUBLIC_PREFIX):
            return await call_next(request)
        user = request.state.user
        if user is None:
            return JSONResponse({'detail': 'Please sign in.'}, status_code=401)
        if user['role'] == 'coach':
            return await call_next(request)
        stream = STREAM.match(path)
        if stream and request.method == 'GET' and stream.group(1) in accounts.shared_with('film', user['player_id']):
            return await call_next(request)
        if path.startswith('/api/chat/'):
            return await call_next(request)  # chat checks membership itself, for coaches and players alike
        if path == '/api/me' or path.startswith('/api/me/'):
            if not user['player_id']:
                return JSONResponse({'detail': 'Your coach has not linked your account to a player yet.'}, status_code=403)
            return await call_next(request)
        return JSONResponse({'detail': 'Players cannot open this.'}, status_code=403)

    def cookie(response, token):
        response.set_cookie(COOKIE, token, max_age=SESSION_HOURS * 3600, httponly=True, samesite='strict', path='/',
                            secure=os.environ.get('COOKIE_SECURE') == '1')

    def address(request):
        return request.client.host if request.client else 'local'

    def me(request):
        user = request.state.user
        if user is None:
            raise HTTPException(401, 'Please sign in.')
        return user

    def coach(request):
        user = me(request)
        if user['role'] != 'coach':
            raise HTTPException(403, 'Coaches only.')
        return user

    def player_of(request):
        user = me(request)
        if user['role'] != 'player' or not user['player_id']:
            raise HTTPException(403, 'Players only.')
        return user['player_id']

    # --- sign in / out ------------------------------------------------------
    @app.post('/api/auth/login')
    def login(body: dict, request: Request, response: Response):
        try:
            token, user = accounts.login(body.get('email'), body.get('password'), body.get('role'), address(request))
        except AuthError as error:
            fail(error)
        cookie(response, token)
        return {'user': user}

    @app.post('/api/auth/join')
    def join(body: dict, request: Request, response: Response):
        try:
            accounts.join(body.get('code'), body.get('email'), body.get('password'), body.get('name'), address(request))
            token, user = accounts.login(body.get('email'), body.get('password'), 'player', address(request))
        except AuthError as error:
            fail(error)
        cookie(response, token)
        return {'user': user}

    @app.post('/api/auth/logout')
    def logout(request: Request, response: Response):
        accounts.logout(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path='/')
        return {'ok': True}

    @app.get('/api/auth/me')
    def who(request: Request):
        return {'user': me(request)}

    # --- the player version -------------------------------------------------
    def player_card(pid):
        p = next((p for p in DEMO['players'] if p['id'] == pid), None)
        return {k: p.get(k) for k in ('id', 'name', 'number', 'position', 'position_group')} if p else None

    @app.get('/api/me')
    def my_profile(request: Request):
        return {'user': me(request), 'player': player_card(player_of(request))}

    @app.get('/api/me/homework')
    def my_homework(request: Request):
        pid = player_of(request)
        out = []
        for m in store.list():
            for i in m['items']:
                if i['kind'] != 'action' or not applies_to(i, pid) or i.get('sensitive') or i.get('topic') in SENSITIVE_TOPICS:
                    continue
                out.append({'id': i['id'], 'meeting_id': m['id'], 'date': m['date'], 'text': i['text'], 'skill': i.get('skill'),
                            'due_date': i.get('due_date'), 'completed': bool(i.get('completed'))})
        return sorted(out, key=lambda h: (h['completed'], h['due_date'] or '9999', h['date']))

    @app.get('/api/me/calendar')
    def my_calendar(request: Request, start: str = '', end: str = ''):
        player_of(request)
        first = start or date.today().isoformat()
        last = end or (date.fromisoformat(first) + timedelta(days=42)).isoformat()
        try:
            occ = expand_events(notebook.list_events(), first, last)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        keep = ('title', 'type', 'start_at', 'end_at', 'duration_min', 'location', 'opponent', 'home_away', 'date')
        return [{k: o.get(k) for k in keep if k in o} for o in occ if o.get('type') in TEAM_EVENT_TYPES]

    @app.get('/api/me/notes')
    def my_notes(request: Request):
        return accounts.notes(player_of(request))

    @app.post('/api/me/notes', status_code=201)
    def add_note(body: dict, request: Request):
        try:
            return accounts.save_note(player_of(request), body.get('body'))
        except AuthError as error:
            fail(error)

    @app.put('/api/me/notes/{note_id}')
    def edit_note(note_id: int, body: dict, request: Request):
        try:
            return accounts.save_note(player_of(request), body.get('body'), note_id)
        except AuthError as error:
            fail(error)

    @app.delete('/api/me/notes/{note_id}', status_code=204)
    def remove_note(note_id: int, request: Request):
        try:
            accounts.delete_note(player_of(request), note_id)
        except AuthError as error:
            fail(error)

    @app.get('/api/me/films')
    def my_films(request: Request):
        allowed = accounts.shared_with('film', player_of(request))
        keep = ('id', 'title', 'film_date', 'source_type', 'link_kind', 'embed_id', 'playable', 'file_ext')
        films = [{k: f.get(k) for k in keep} | ({'link': f.get('source_ref')} if f.get('source_type') == 'link' else {})
                 for f in film_room.list_films() if str(f['id']) in allowed]
        return films

    @app.get('/api/me/strategy')
    def my_boards(request: Request):
        allowed = accounts.shared_with('strategy', player_of(request))
        return [b for b in strategy.list_boards(store) if b['id'] in allowed]

    @app.get('/api/me/strategy/{board_id}')
    def my_board(board_id: str, request: Request):
        if board_id not in accounts.shared_with('strategy', player_of(request)):
            raise HTTPException(404, 'Board not found.')
        return strategy.get_board(store, board_id)

    # --- the coach's Team & invites ----------------------------------------
    @app.get('/api/team/accounts')
    def team_accounts(request: Request):
        coach(request)
        return accounts.accounts()

    @app.patch('/api/team/accounts/{user_id}')
    def link_account(user_id: int, body: dict, request: Request):
        coach(request)
        try:
            accounts.link_player(user_id, body.get('player_id') or None, roster_ids())
        except AuthError as error:
            fail(error)
        return accounts.accounts()

    @app.get('/api/team/invites')
    def team_invites(request: Request):
        coach(request)
        return accounts.invites()

    @app.post('/api/team/invites', status_code=201)
    def new_invite(body: dict, request: Request):
        user = coach(request)
        try:
            return accounts.create_invite(user['id'], body.get('player_id') or None, roster_ids())
        except AuthError as error:
            fail(error)

    @app.post('/api/team/invites/{code}/revoke')
    def revoke(code: str, request: Request):
        coach(request)
        try:
            return accounts.revoke_invite(code)
        except AuthError as error:
            fail(error)

    @app.get('/api/team/shares')
    def team_shares(request: Request):
        coach(request)
        return {'film': accounts.shares('film'), 'strategy': accounts.shares('strategy'),
                'films': [{'id': str(f['id']), 'title': f['title'], 'date': f.get('film_date')} for f in film_room.list_films()],
                'boards': [{'id': b['id'], 'title': b['title'], 'date': b.get('date')} for b in strategy.list_boards(store)]}

    @app.put('/api/team/shares/{kind}/{item_id}')
    def share(kind: str, item_id: str, body: dict, request: Request):
        coach(request)
        known = {'film': lambda: {str(f['id']) for f in film_room.list_films()}, 'strategy': lambda: {b['id'] for b in strategy.list_boards(store)}}
        if kind not in known:
            raise HTTPException(422, 'Unknown item type.')
        if item_id not in known[kind]():
            raise HTTPException(404, 'Item not found.')
        try:
            return {'audience': accounts.set_share(kind, item_id, body.get('audience'), roster_ids())}
        except AuthError as error:
            fail(error)
