"""DRF pieces: session auth that ALWAYS checks CSRF, role permissions, and FastAPI-style error JSON ({"detail": ...})."""
from rest_framework import exceptions, permissions
from rest_framework.authentication import SessionAuthentication


class CsrfSessionAuthentication(SessionAuthentication):
    """Django session auth; unsafe requests must carry the CSRF token (X-CSRFToken)."""

    def authenticate_header(self, request):
        return 'Session'  # makes DRF answer 401 (not 403) when you are not signed in


class IsCoach(permissions.BasePermission):
    message = 'Coaches only.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == 'coach')


class IsLinkedPlayer(permissions.BasePermission):
    message = 'Players only.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == 'player' and u.player_id)


def exception_handler(exc, context):
    from rest_framework.views import exception_handler as drf_handler  # late import: avoids a circular import
    response = drf_handler(exc, context)
    if response is not None and isinstance(exc, exceptions.NotAuthenticated):
        response.data = {'detail': 'Please sign in.'}
    return response
