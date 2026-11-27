"""Step 1 of the move to Django: Django serves EVERY remaining /api route at the same address,
by running the existing, tested route code (backend/*.py) inside a Django view.

- Django does the parts that must be Django's: sign-in sessions, CSRF, the access rules
  (accounts.middleware), security headers and the URL routing.
- The route code is reused unchanged, so the JSON shapes stay identical for the frontend.
- Each area is then rewritten as native Django models/views, one at a time (see PARITY.md),
  and removed from this bridge when it is.
"""
import os
from functools import lru_cache
from pathlib import Path

from asgiref.sync import sync_to_async
from django.conf import settings
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse

# Routes Django already serves natively (never reach the bridge): accounts, sessions, sharing, chat.
NATIVE_PREFIXES = ('/api/auth/', '/api/team/', '/api/me/', '/api/chat/')
NATIVE_EXACT = ('/api/me', '/api/health')


def legacy_db_path():
    """The SQLite file the reused modules use: the Django database itself while it is SQLite."""
    explicit = os.environ.get('COACH_DB_PATH')
    if explicit:
        return Path(explicit)
    name = settings.DATABASES['default']['NAME']
    if settings.DATABASES['default']['ENGINE'].endswith('sqlite3') and name and name != ':memory:':
        return Path(name)
    raise RuntimeError('The reused modules need SQLite until each area is moved to Django models. Set COACH_DB_PATH.')


@lru_cache(maxsize=1)
def legacy():
    os.environ['FALCON_EMBEDDED'] = '1'
    os.environ.setdefault('COACH_DB_PATH', str(legacy_db_path()))
    os.environ.setdefault('COACH_FILM_DIR', str(settings.REPO_DIR / 'data' / 'film'))
    from backend import main  # creates the reused stores on the database above
    from roster import service as roster_service
    roster_service.apply()  # the roster is a Django model now: its players win over the old table
    from schedule import service as schedule_service
    schedule_service.take_over(main.notebook)  # events and played lists are Django models now
    from meetings import store as meeting_store
    meeting_store.take_over(main.store)  # meetings, extraction drafts and review logs are Django models now
    from notes import service as notes_service
    notes_service.take_over(main.notebook)  # notes, folders, settings and the bell are Django models now
    from backend import security
    security.set_private_mode(notes_service.settings()['privacy']['private_mode'])
    from film import room as film_room
    film_room.take_over(main.film_room, settings.FILM_DIR)  # the film room is Django models now
    return main


def _scope(request, app):
    return {
        'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1', 'method': request.method, 'scheme': request.scheme,
        'path': request.path, 'raw_path': request.path.encode(), 'root_path': '', 'app': app,
        'query_string': request.META.get('QUERY_STRING', '').encode('latin-1'),
        'headers': [(k.lower().encode('latin-1'), v.encode('latin-1')) for k, v in request.headers.items()],
        'client': (request.META.get('REMOTE_ADDR') or '127.0.0.1', 0), 'server': ('127.0.0.1', 8002),
    }


async def dispatch(request, rest=''):
    """Run the matching reused route and hand its answer back as a Django response (streamed when it streams)."""
    import asyncio

    if request.path.startswith(NATIVE_PREFIXES) or request.path in NATIVE_EXACT:
        return JsonResponse({'detail': 'Not Found'}, status=404)
    main = await sync_to_async(legacy)()
    scope = _scope(request, main.app)
    chunk_size = 1024 * 1024
    done_reading = False

    async def receive():
        nonlocal done_reading
        if done_reading:
            await asyncio.Event().wait()  # like a real server: nothing more until the client goes away
        data = await sync_to_async(request.read)(chunk_size)  # streamed: large film uploads are not held in memory
        done_reading = len(data) < chunk_size
        return {'type': 'http.request', 'body': data, 'more_body': not done_reading}

    queue = asyncio.Queue()

    async def send(message):
        await queue.put(message)

    async def run():
        try:
            await main.app(scope, receive, send)
        finally:
            await queue.put(None)

    task = asyncio.ensure_future(run())
    start = await queue.get()
    if start is None:
        await task
        return JsonResponse({'detail': 'No response.'}, status=500)
    status = start['status']
    headers = [(k.decode('latin-1'), v.decode('latin-1')) for k, v in start.get('headers', [])]
    ctype = next((v for k, v in headers if k.lower() == 'content-type'), None)
    first = await queue.get()
    keep = [(k, v) for k, v in headers if k.lower() not in ('content-length', 'content-type', 'transfer-encoding', 'x-frame-options',
                                                            'x-content-type-options', 'referrer-policy', 'permissions-policy', 'cache-control')
            or (k.lower() == 'cache-control' and not request.path.startswith('/api/'))]
    streaming = (ctype or '').startswith(('text/event-stream', 'video/', 'audio/', 'application/octet-stream'))
    if not streaming:  # collect the whole answer (the reused app sends normal answers in a few pieces)
        parts = [(first or {}).get('body', b'')]
        message = first
        while message is not None and message.get('more_body'):
            message = await queue.get()
            if message is not None:
                parts.append(message.get('body', b''))
        await task
        out = HttpResponse(b''.join(parts), status=status, content_type=ctype)
    else:
        async def chunks():
            yield first.get('body', b'')
            while True:
                message = await queue.get()
                if message is None:
                    break
                yield message.get('body', b'')
                if not message.get('more_body'):
                    break
        out = StreamingHttpResponse(chunks(), status=status, content_type=ctype)
    for k, v in keep:
        out[k] = v
    return out
