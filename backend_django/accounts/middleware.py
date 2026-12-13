"""Server-side access rules for /api/ (the same rules as the FastAPI version):

- Not signed in: only /api/health, /api/auth/* and public film-pack links (/api/pack/...).
- Player: only /api/auth/*, /api/me/*, /api/chat/*, GET /api/ai/status (and the video of a film shared with them, added with film).
- Coach: everything.
Each view also checks its own role, so this is a second line of defence, not the only one.
"""
import re

from django.http import JsonResponse

PUBLIC = ('/api/health',)
PUBLIC_PREFIX = ('/api/auth/', '/api/pack/')
PLAYER_PREFIX = ('/api/auth/', '/api/chat/')
STREAM = re.compile(r'^/api/films/(\d+)/stream$')


class ApiAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if not path.startswith('/api/') or request.method == 'OPTIONS' or path in PUBLIC or path.startswith(PUBLIC_PREFIX):
            return self.get_response(request)
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return JsonResponse({'detail': 'Please sign in.'}, status=401)
        if user.role == 'coach':
            return self.get_response(request)
        if path.startswith(PLAYER_PREFIX) or (path == '/api/ai/status' and request.method == 'GET'):
            return self.get_response(request)
        if path == '/api/me' or path.startswith('/api/me/'):
            if not user.player_id:
                return JsonResponse({'detail': 'Your coach has not linked your account to a player yet.'}, status=403)
            return self.get_response(request)
        stream = STREAM.match(path)
        if stream and request.method == 'GET' and user.player_id:
            from features.models import Share
            if stream.group(1) in Share.shared_with('film', user.player_id):
                return self.get_response(request)
        return JsonResponse({'detail': 'Players cannot open this.'}, status=403)


class AppStateMiddleware:
    """Before each API call: the roster list is built from the database (once), and Private mode follows the
    coach's saved setting, so no AI call can slip out with a stale switch."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/api/'):
            from ai.adapters import sync_private_mode
            from roster.service import ensure_applied
            ensure_applied()
            sync_private_mode()
        return self.get_response(request)


class PrivacyHeadersMiddleware:
    """Extra headers the FastAPI app sent: camera/geolocation off, and player data never cached."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response['Permissions-Policy'] = 'camera=(self), microphone=(self), geolocation=()'
        if request.path.startswith('/api/'):
            response['Cache-Control'] = 'no-store'
        return response
