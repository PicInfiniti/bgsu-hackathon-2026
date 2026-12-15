"""The public online demo (DEMO_MODE=1).

- Only made-up data: a fresh synthetic team, seeded at every start and every night (manage.py reset_demo).
- "View as coach" / "View as player" buttons sign in to the demo accounts without a password.
- Private mode is forced on and no Aivana key is set on the server, so no AI call can be made.
- Uploads, deleting, invites, sign-ups and account changes are refused, so visitors can look around and try
  things that are undone at the next reset, but cannot put files or real data on the server.
- Each visitor works on a private copy of the made-up team (sandbox.py), with "Reset my demo".
- Voice and video calls are off: across the internet they need a TURN relay server, which the free demo does not have.
"""
import json
import re

from django.conf import settings
from django.http import JsonResponse

DEMO_TEAM_NAME = 'Demo Hawks (made-up team)'
# Demo accounts use example.com addresses (a domain reserved for examples), with no school or real person.
DEMO_EMAILS = {'coach': 'coach@demo.example.com', 'player': 'jordan@demo.example.com', 'taylor': 'taylor@demo.example.com'}
CALLS_OFF = 'Calls are off in the online demo: calls across the internet need a TURN relay server, which this free demo does not have.'

UPLOADS = re.compile(r'^/api/(films/\d+/upload|notes/transcribe|voice/separate)$')
ACCOUNT_CHANGES = re.compile(r'^/api/(auth/join|team/invites(/.*)?|team/accounts(/.*)?)$')


def on():
    return bool(getattr(settings, 'DEMO_MODE', False))


def refuse(message):
    return JsonResponse({'detail': message, 'demo': True}, status=403)


def _json(request):
    try:
        data = json.loads(request.body or b'{}')
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _has_photo(data):
    return any(isinstance(a, dict) and a.get('kind') == 'photo' for a in data.get('attachments') or [])


def check(request):
    """None when the request is fine in the demo, otherwise the 403 to send."""
    path, method = request.path, request.method
    if path.startswith('/admin'):
        return JsonResponse({'detail': 'Not found.'}, status=404)
    if not path.startswith('/api/') or method in ('GET', 'HEAD', 'OPTIONS'):
        return None
    if method == 'DELETE':
        return refuse('Deleting is off in the online demo. Everything resets every night anyway.')
    if UPLOADS.match(path):
        return refuse('Uploading files and recordings is off in the online demo.')
    if ACCOUNT_CHANGES.match(path):
        return refuse('Sign-ups, invites and account changes are off in the online demo.')
    if path == '/api/me/profile' or path.startswith('/api/auth/password'):
        return refuse('Account changes are off in the online demo.')
    if path.startswith('/api/notes') and _has_photo(_json(request)):
        return refuse('Adding photos is off in the online demo. Typing, the pen and everything else work.')
    if path == '/api/settings':
        data = _json(request)
        if (data.get('privacy') or {}).get('private_mode') is False:
            return refuse('Private mode stays on in the online demo: it makes no AI calls.')
        if (data.get('profile') or {}).get('photo'):
            return refuse('Profile photos are off in the online demo.')
    return None


class DemoGuardMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if on():
            refused = check(request)
            if refused is not None:
                return refused
        return self.get_response(request)
