"""Sign-in, sign-out, invites and Team & invites, with the SAME URLs and JSON as the FastAPI version."""
import json
import os

from axes.handlers.proxy import AxesProxyHandler
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from backend.core import DEMO

from .models import TOUR_STATES, TOURS_BY_ROLE, Invite, User, email_key
from . import demo
from .permissions import IsCoach

JOIN_TRIES, JOIN_WINDOW = 10, 15 * 60   # wrong invite codes allowed per address, per 15 minutes
DEMO_ALIAS = {'coach': 'coach.demo@bgsu.edu', 'player': 'jordan.demo@bgsu.edu'}


def demo_alias(role):
    from . import demo
    return (demo.DEMO_EMAILS if demo.on() else DEMO_ALIAS)['player' if role == 'player' else 'coach']


def demo_login_enabled():
    return os.environ.get('DEMO_LOGIN') == '1'


def roster_ids():
    return {p['id'] for p in DEMO['players']}


def detail(message, status):
    return JsonResponse({'detail': message}, status=status)


def locked_out(request, credentials, *args, **kwargs):
    return detail('Too many attempts. Wait 15 minutes and try again.', 429)


def body(request):
    try:
        data = json.loads(request.body or b'{}')
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


@require_GET
@ensure_csrf_cookie
def health(request):
    from backend import security
    return JsonResponse({'ok': True, 'aivana_configured': bool(os.environ.get('AIVANA_API_KEY')),
                         'encryption': security.encryption_enabled(), 'private_mode': security.private_mode(), 'server': 'django',
                         'demo': demo.on()})


@require_POST
@csrf_protect
def demo_view(request):
    """Online demo only: "View as coach" / "View as player" sign in to the made-up demo accounts, no password."""
    if not demo.on():
        return detail('Not found.', 404)
    data = body(request) or {}
    role = data.get('role')
    if role not in ('coach', 'player'):
        return detail('Choose coach or player.', 422)
    from . import sandbox
    if sandbox.enabled() and not sandbox.create(request):   # a private copy of the made-up team for this visitor
        return detail(sandbox.FULL, 503)
    user = User.objects.filter(email_key=email_key(demo_alias(role)), is_active=True).first()
    if user is None:
        return detail('The demo is being reset. Try again in a minute.', 503)
    user.backend = 'accounts.backends.EmailBackend'
    login(request, user)
    return JsonResponse({'user': user.public()})


@require_POST
@csrf_protect
def demo_reset_view(request):
    """Online demo only: "Reset my demo" puts this visitor's copy back to the fresh made-up team, signed in again."""
    from . import sandbox
    if not (demo.on() and sandbox.enabled()):
        return detail('Not found.', 404)
    if not request.user.is_authenticated or not getattr(request, 'sandbox_id', None):
        return detail('Sign in to the demo first.', 401)
    role = 'player' if request.user.role == 'player' else 'coach'
    sandbox.reset(request)
    request.session.flush()   # the fresh copy has no sessions: start a new one
    user = User.objects.filter(email_key=email_key(demo_alias(role)), is_active=True).first()
    user.backend = 'accounts.backends.EmailBackend'
    login(request, user)
    return JsonResponse({'user': user.public(), 'reset': True})


@require_GET
@ensure_csrf_cookie
def csrf(request):
    """Gives the page its CSRF cookie before it signs in."""
    return JsonResponse({'ok': True})


@require_POST
@csrf_protect
def login_view(request):
    data = body(request)
    if data is None or not isinstance(data.get('email'), str) or not isinstance(data.get('password'), str):
        return detail('Enter your email and password.', 422)
    email, password, wanted = data['email'], data['password'], data.get('role')
    if demo_login_enabled() and email.strip().lower() == 'demo' and password == 'demo':
        user = User.objects.filter(email_key=email_key(demo_alias(wanted)), is_active=True).first()
        if user is None:
            return detail('The demo accounts are missing. Run: python manage.py migrate', 503)
        user.backend = 'accounts.backends.EmailBackend'
    else:
        if AxesProxyHandler.is_locked(request, {'username': email}):
            return locked_out(request, None)
        user = authenticate(request, username=email, password=password)
        if user is None:
            if AxesProxyHandler.is_locked(request, {'username': email}):
                return locked_out(request, None)
            return detail('Email or password is not correct.', 401)
    if wanted in ('coach', 'player') and wanted != user.role:
        return detail(f"This account is a {user.role} account. Choose \"I'm a {user.role.capitalize()}\" to sign in.", 403)
    login(request, user)
    return JsonResponse({'user': user.public()})


@require_POST
@csrf_protect
def join_view(request):
    data = body(request) or {}
    code = (data.get('code') or '').strip().upper() if isinstance(data.get('code'), str) else ''
    tries_key = 'join-tries:' + (request.META.get('REMOTE_ADDR') or '?')
    if cache.get(tries_key, 0) >= JOIN_TRIES:
        return detail('Too many wrong invite codes. Wait 15 minutes, then try again.', 429)
    invite = Invite.objects.filter(code=code).first()
    if invite is None:
        cache.set(tries_key, cache.get(tries_key, 0) + 1, JOIN_WINDOW)  # invite codes cannot be guessed by trying many
        return detail('This invite code is not valid. Ask your coach for a new one.', 404)
    if invite.state != 'open':
        return detail(f'This invite code is {invite.state}. Ask your coach for a new one.', 410)
    email, password = data.get('email'), data.get('password')
    if not isinstance(email, str) or '@' not in email or len(email) > 254:
        return detail('Enter a valid email address.', 422)
    if not isinstance(password, str) or not 10 <= len(password) <= 200:
        return detail('Use a password of 10 to 200 characters.', 422)
    if invite.player_id and User.objects.filter(player_id=invite.player_id).exists():
        return detail('This player already has an account. Ask your coach for help.', 409)
    try:
        with transaction.atomic():
            name = data.get('name') if isinstance(data.get('name'), str) else ''
            user = User.objects.create_user(email, password, 'player', invite.player_id, name.strip()[:100], invite.team)
            invite.used_by = user
            invite.save(update_fields=['used_by'])
    except IntegrityError:
        return detail('An account with this email already exists.', 409)
    user.backend = 'accounts.backends.EmailBackend'
    login(request, user)
    return JsonResponse({'user': user.public()})


@require_POST
@csrf_protect
def logout_view(request):
    logout(request)
    return JsonResponse({'ok': True})


@require_GET
def me_view(request):
    if not request.user.is_authenticated:
        return detail('Please sign in.', 401)
    return JsonResponse({'user': request.user.public()})


@require_POST
@csrf_protect
def tour_view(request):
    """Remember that this account finished or closed a guided tour; state null forgets it (Replay tour)."""
    if not request.user.is_authenticated:
        return detail('Please sign in.', 401)
    data = body(request)
    if not isinstance(data, dict) or data.get('id') not in TOURS_BY_ROLE.get(request.user.role, ()) or data.get('state') not in (*TOUR_STATES, None):
        return detail('Unknown tour.', 422)
    tours = dict(request.user.tours or {})
    if data['state'] is None:
        tours.pop(data['id'], None)
    else:
        tours[data['id']] = data['state']
    request.user.tours = tours
    request.user.save(update_fields=['tours'])
    return JsonResponse({'tours': tours})


# --- Team & invites (coach) -------------------------------------------------
@api_view(['GET'])
@permission_classes([IsCoach])
def team_accounts(request):
    return Response([u.public() for u in User.objects.filter(team=request.user.team).order_by('role', 'id')])


@api_view(['PATCH'])
@permission_classes([IsCoach])
def link_account(request, user_id):
    player_id = request.data.get('player_id') or None
    if player_id is not None and player_id not in roster_ids():
        return Response({'detail': 'Choose a player from the roster.'}, status=422)
    user = User.objects.filter(id=user_id, team=request.user.team).first()
    if user is None:
        return Response({'detail': 'Account not found.'}, status=404)
    if user.role != 'player':
        return Response({'detail': 'Only player accounts are linked to a roster player.'}, status=422)
    if player_id and User.objects.filter(player_id=player_id).exclude(id=user.id).exists():
        return Response({'detail': 'Another account is already linked to this player.'}, status=409)
    user.player_id = player_id
    user.save(update_fields=['player_id'])
    from django.contrib.sessions.models import Session
    for s in Session.objects.all():  # sign them in again with the new link
        if str(s.get_decoded().get('_auth_user_id')) == str(user.id):
            s.delete()
    return Response([u.public() for u in User.objects.filter(team=request.user.team).order_by('role', 'id')])


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def invites(request):
    if request.method == 'POST':
        player_id = request.data.get('player_id') or None
        if player_id is not None and player_id not in roster_ids():
            return Response({'detail': 'Choose a player from the roster.'}, status=422)
        return Response(Invite.create(request.user, player_id).public(), status=201)
    return Response([i.public() for i in Invite.objects.filter(team=request.user.team).order_by('-created_at')])


@api_view(['POST'])
@permission_classes([IsCoach])
def revoke_invite(request, code):
    invite = Invite.objects.filter(code=code, team=request.user.team).first()
    if invite is None:
        return Response({'detail': 'Invite not found.'}, status=404)
    invite.revoked = True
    invite.save(update_fields=['revoked'])
    return Response(invite.public())
