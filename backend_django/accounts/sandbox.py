"""Online demo: a private copy of the made-up team for every visitor (DEMO_MODE=1 with SQLite).

"View as coach" / "View as player" copies a seeded template database to a new file and remembers it in a signed
cookie. Every request from that browser then runs against its own copy, so visitors never see each other's changes.
"Reset my demo" copies the template over it again. Copies are deleted after DEMO_SANDBOX_IDLE_MINUTES without use,
at most DEMO_SANDBOX_MAX exist at once (new visitors are asked to come back when it is full), and all of them go at
every nightly reset and every restart. Nothing here is ever used outside the online demo.

How: Django keeps one connection object per thread, and under Daphne every request's synchronous part runs to the
end in one shared thread, one request at a time. The middleware swaps that thread's "default" connection for one
on the visitor's file for the length of the request and puts the original back afterwards. Streaming responses run
later and must not touch the database (in the demo they don't: AI is off and the brief is made by code).
"""
import secrets
import shutil
import sqlite3
import time
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.db import connections

COOKIE = 'falcon_sandbox'
SALT = 'falcon.demo.sandbox'
FULL = 'The online demo is full right now. Please try again in a few minutes.'


def enabled():
    return bool(getattr(settings, 'DEMO_MODE', False) and getattr(settings, 'DEMO_SANDBOXES', False)
                and settings.DATABASES['default']['ENGINE'].endswith('sqlite3'))


def folder():
    path = Path(settings.DEMO_SANDBOX_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def template_path():
    return folder() / 'template.sqlite3'


def file_for(sandbox_id):
    return folder() / f'sandbox-{sandbox_id}.sqlite3'


def _valid_id(value):
    return isinstance(value, str) and len(value) == 32 and all(c in '0123456789abcdef' for c in value)


# ---------- template and clean-up ----------
def build_template():
    """Copy the freshly seeded demo database (after reset_demo) to the template every sandbox starts from."""
    connection = connections['default']
    connection.ensure_connection()
    tmp = template_path().with_suffix('.tmp')
    target = sqlite3.connect(tmp)
    try:
        connection.connection.backup(target)   # SQLite's own online copy: consistent even while serving
    finally:
        target.close()
    tmp.replace(template_path())


def _sandboxes():
    return sorted(folder().glob('sandbox-*.sqlite3'))


def _remove(path):
    for p in (path, Path(f'{path}-journal'), Path(f'{path}-wal'), Path(f'{path}-shm')):
        try:
            p.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass   # still open on Windows; the next clean-up gets it


def remove_all():
    for path in _sandboxes():
        _remove(path)


def clean_up(now=None):
    """Delete copies not used for DEMO_SANDBOX_IDLE_MINUTES. Returns how many are left."""
    now = now or time.time()
    left = 0
    for path in _sandboxes():
        try:
            idle = now - path.stat().st_mtime
        except FileNotFoundError:
            continue
        if idle > settings.DEMO_SANDBOX_IDLE_MINUTES * 60:
            _remove(path)
        else:
            left += 1
    return left


# ---------- switching a request to a sandbox ----------
def _open(request, path):
    """Point this thread's default connection at `path` until the middleware ends the request."""
    current = connections['default']
    if getattr(request, '_sandbox_original', None) is None:
        request._sandbox_original = current
    else:
        current.close()   # switching again (reset): close the previous sandbox connection
    wrapper = current.__class__({**current.settings_dict, 'NAME': str(path), 'CONN_MAX_AGE': 0}, alias='default')
    connections['default'] = wrapper


def _restore(request):
    original = getattr(request, '_sandbox_original', None)
    if original is not None:
        connections['default'].close()
        connections['default'] = original
        request._sandbox_original = None


def create(request):
    """New copy for this browser (demo sign-in). Returns False when the demo is full or not ready."""
    if not template_path().is_file():
        return False
    if clean_up() >= settings.DEMO_SANDBOX_MAX:
        return False
    sandbox_id = secrets.token_hex(16)
    shutil.copyfile(template_path(), file_for(sandbox_id))
    _open(request, file_for(sandbox_id))
    request.sandbox_id = sandbox_id
    return True


def reset(request):
    """Copy the template over this browser's copy. Returns False without a copy."""
    sandbox_id = getattr(request, 'sandbox_id', None)
    if not sandbox_id or not template_path().is_file():
        return False
    connections['default'].close()
    shutil.copyfile(template_path(), file_for(sandbox_id))
    _open(request, file_for(sandbox_id))
    return True


class SandboxMiddleware:
    """Runs each request from a demo visitor against that visitor's own copy (see the module text)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not enabled():
            return self.get_response(request)
        request.sandbox_id, request._sandbox_original = None, None
        raw = request.COOKIES.get(COOKIE)
        stale = False
        if raw:
            try:
                value = signing.loads(raw, salt=SALT, max_age=settings.DEMO_SANDBOX_IDLE_MINUTES * 60)
            except signing.BadSignature:
                value, stale = None, True
            if _valid_id(value) and file_for(value).is_file():
                file_for(value).touch()   # in use: not idle
                request.sandbox_id = value
                _open(request, file_for(value))
            else:
                stale = True
        try:
            response = self.get_response(request)
        finally:
            _restore(request)
        if request.sandbox_id:   # sent again on every response, so the copy lasts while the visitor is active
            response.set_cookie(COOKIE, signing.dumps(request.sandbox_id, salt=SALT), max_age=settings.DEMO_SANDBOX_IDLE_MINUTES * 60,
                                httponly=True, samesite='Lax', secure=request.is_secure())
        elif stale and not request.sandbox_id:
            response.delete_cookie(COOKIE, samesite='Lax')
        return response
