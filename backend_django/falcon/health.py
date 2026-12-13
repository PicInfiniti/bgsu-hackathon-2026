"""GET /healthz answers "ok" before Django checks the Host header or redirects to HTTPS, so the hosting platform's
health check works whatever address it uses. It reveals nothing (no settings, no data)."""
from django.http import HttpResponse


class HealthzMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/healthz' and request.method in ('GET', 'HEAD'):
            return HttpResponse('ok', content_type='text/plain')
        return self.get_response(request)
