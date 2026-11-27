"""Notebook API on Django: notes, versions, attachments, folders, settings, bell, player status and development.
Same addresses and JSON as before. Coaches only."""
from datetime import date, datetime, timedelta

from django.http import FileResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach
from backend import coach_logic as logic
from backend import security
from backend.core import DEMO
from backend.notebook import expand_events

from . import service


def body(request):
    return request.data if isinstance(request.data, dict) else {}


def fail(error):
    if isinstance(error, KeyError):
        return Response({'detail': str(error.args[0]) if error.args else 'Not found.'}, status=404)
    return Response({'detail': str(error)}, status=422)


def meetings():
    from meetings import store
    return store.all_meetings()


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def notes(request):
    try:
        if request.method == 'POST':
            return Response(service.create_note(body(request)), status=201)
        return Response(service.list_notes(request.GET.get('notebook'), request.GET.get('search'), request.GET.get('folder')))
    except (ValueError, KeyError) as error:
        return fail(error)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsCoach])
def note(request, note_id):
    try:
        if request.method == 'GET':
            return Response(service.get_note(note_id))
        if request.method == 'PATCH':
            return Response(service.update_note(note_id, body(request)))
        service.delete_note(note_id)
        return Response(status=204)
    except (ValueError, KeyError) as error:
        return fail(error)


@api_view(['GET'])
@permission_classes([IsCoach])
def attachment(request, note_id, attachment_id):
    try:
        path = service.attachment_path(note_id, attachment_id)
    except KeyError as error:
        return fail(error)
    response = FileResponse(open(path, 'rb'), content_type='image/png' if path.suffix == '.png' else 'image/jpeg')
    response['Cache-Control'] = 'private, max-age=3600'
    return response


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def versions(request, note_id):
    try:
        if request.method == 'POST':
            return Response(service.add_version(note_id, body(request)), status=201)
        return Response(service.versions(note_id))
    except (ValueError, KeyError) as error:
        return fail(error)


@api_view(['POST'])
@permission_classes([IsCoach])
def restore(request, note_id, version_id):
    try:
        return Response(service.restore_version(note_id, version_id))
    except KeyError as error:
        return fail(error)


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def folders(request):
    if request.method == 'POST':
        try:
            return Response(service.create_folder(body(request)), status=201)
        except ValueError as error:
            return fail(error)
    return Response(service.folders(include_archived=request.GET.get('archived') in ('true', '1', 'True')))


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsCoach])
def folder(request, folder_id):
    try:
        if request.method == 'PATCH':
            return Response(service.update_folder(folder_id, body(request)))
        return Response(service.delete_folder(folder_id))
    except (ValueError, KeyError) as error:
        return fail(error)


@api_view(['POST'])
@permission_classes([IsCoach])
def move(request, note_id):
    try:
        return Response(service.move_note(note_id, body(request).get('folder_id')))
    except (ValueError, KeyError) as error:
        return fail(error)


@api_view(['GET', 'PATCH'])
@permission_classes([IsCoach])
def settings(request):
    if request.method == 'GET':
        return Response(service.settings())
    try:
        saved = service.update_settings(body(request))
    except ValueError as error:
        return fail(error)
    security.set_private_mode(saved['privacy']['private_mode'])
    return Response(saved)


@api_view(['GET'])
@permission_classes([IsCoach])
def statuses(request):
    return Response(logic.player_statuses(meetings(), DEMO['players'], date.today().isoformat()))


@api_view(['GET'])
@permission_classes([IsCoach])
def development(request, player_id):
    from schedule import service as schedule_service
    if player_id not in {p['id'] for p in DEMO['players']}:
        return Response({'detail': 'Player not found.'}, status=404)
    return Response({'games_played': schedule_service.games_played(player_id),
                     'standards': logic.standard_counts(meetings(), player_id, date.today().isoformat())})


@api_view(['GET'])
@permission_classes([IsCoach])
def notifications(request):
    from meetings import store
    from schedule import service as schedule_service
    now = datetime.now()
    upcoming = expand_events(schedule_service.list_events(), now.date().isoformat(), (now.date() + timedelta(days=1)).isoformat())
    candidates = logic.notification_candidates(store.all_meetings(), DEMO['players'], upcoming, service.list_notes(), store.unsaved_runs(), now)
    candidates += film_notifications(now)
    return Response(service.sync_notifications(candidates))


def film_notifications(now):
    """Film reminders come from the film area (reused code until it moves)."""
    from django.conf import settings
    from film.logic import film_notifications as bell
    from film.room import FilmRoom
    return bell(FilmRoom(settings.FILM_DIR), now)


@api_view(['POST'])
@permission_classes([IsCoach])
def read(request):
    ids = body(request).get('ids')
    if ids is not None and (not isinstance(ids, list) or not all(isinstance(i, int) for i in ids)):
        return Response({'detail': 'ids must be a list of numbers.'}, status=422)
    service.mark_notifications_read(ids)
    return Response({'ok': True})
