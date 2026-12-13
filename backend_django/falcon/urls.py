from django.conf import settings
from django.http import FileResponse, HttpResponseNotFound
from django.urls import include, path, re_path
from django.views.decorators.http import require_GET

from accounts.admin import coach_admin


# The page may only run its own scripts. Inline style attributes are used for layout values (grid columns, colours).
# Film links embed YouTube and Vimeo players; video thumbnails come from i.ytimg.com.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://i.ytimg.com; "
       "media-src 'self' blob:; connect-src 'self'; font-src 'self' data:; "
       "frame-src https://www.youtube-nocookie.com https://www.youtube.com https://player.vimeo.com; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


@require_GET
def page(request, rest=''):
    """The built page (frontend/dist/index.html) for /, /login, /signup, /workspace and /pack/..., so one server
    runs the whole app when hosted. Locally, Vite on 5175 serves the page instead."""
    index = settings.FRONTEND_DIST / 'index.html'
    if not index.is_file():
        return HttpResponseNotFound('The page is not built. Run npm run build in frontend/.')
    response = FileResponse(open(index, 'rb'), content_type='text/html; charset=utf-8')
    response['Cache-Control'] = 'no-cache'
    response['Content-Security-Policy'] = CSP
    return response


urlpatterns = [
    path('admin/', coach_admin.urls),
    path('', include('ai.urls')),  # before notes: /api/notes/transcribe is not a note id
    path('', include('accounts.urls')),
    path('', include('features.native_urls')),
    path('', include('chat.urls')),
    path('', include('roster.urls')),
    path('', include('schedule.urls')),
    path('', include('meetings.urls')),
    path('', include('notes.urls')),
    path('', include('film.urls')),
    path('', include('boards.urls')),
    re_path(r'^(?:|login/?|signup/?|workspace/?|pack/[A-Za-z0-9_-]+/?)$', page),
]
