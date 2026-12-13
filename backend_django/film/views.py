"""Film room API on Django (same addresses and JSON as before). Coaches only, except:
- a player may stream the video of a film the coach shared with them;
- film-pack links (/api/pack/<token>) work without signing in (the token is the key; they expire and can be revoked)."""
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import IsCoach
from backend import aivana, aivana_notes, security
from backend import coach_logic as logic
from backend.core import DEMO
from backend.film import ConflictError, next_game, repeat_corrections
from backend.notebook import expand_events

from ai.usage import feature

from .logic import demo_film_recap, mmss
from .room import FilmRoom
from ai.status import error_response

MIME = {'mp4': 'video/mp4', 'm4v': 'video/mp4', 'mov': 'video/quicktime', 'webm': 'video/webm', 'ogv': 'video/ogg', 'ogg': 'video/ogg',
        'avi': 'video/x-msvideo', 'mkv': 'video/x-matroska', 'wmv': 'video/x-ms-wmv', 'flv': 'video/x-flv', 'mpg': 'video/mpeg', 'mpeg': 'video/mpeg'}


def room():
    return FilmRoom(settings.FILM_DIR)


def roster():
    return {p['id'] for p in DEMO['players']}


def rooms():
    return {p['position_group'] for p in DEMO['players']}


def body(request):
    return request.data if isinstance(request.data, dict) else {}


def guard(fn, status=200):
    try:
        result = fn()
    except KeyError as error:
        return Response({'detail': str(error.args[0]) if error.args else 'Not found.'}, status=404)
    except ConflictError as error:
        return Response({'detail': str(error)}, status=409)
    except aivana.AivanaError as error:
        return error_response(error)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    return Response(status=204) if status == 204 else Response(result, status=status)


def body_mode(data):
    mode = (data or {}).get('mode', 'live')
    if mode not in ('demo', 'live'):
        raise ValueError('Choose demo or live mode.')
    return 'demo' if security.private_mode() else mode


def meetings():
    from meetings import store
    return store.all_meetings()


# ---------- films ----------
@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def films(request):
    film = room()
    if request.method == 'POST':
        return guard(lambda: film.create_film(body(request), roster()), 201)
    items = film.list_films()
    q = request.GET
    if q.get('kind'):
        items = [f for f in items if f['kind'] == q['kind']]
    if q.get('assigned_to'):
        items = [f for f in items if (f['assigned_to'] or '').lower() == q['assigned_to'].lower()]
    if q.get('room'):
        ids = {p['id'] for p in DEMO['players'] if p['position_group'] == q['room']}
        items = [f for f in items if ids & set(f['player_ids'])]
    if q.get('search'):
        words = q['search'].lower()
        note_films = {n['film_id'] for n in film.film_notes() if words in n['text'].lower() or words in ' '.join(n['tags'])}
        names = {p['id'] for p in DEMO['players'] if words in p['name'].lower() or words == f"#{p['number']}"}
        items = [f for f in items if words in f"{f['title']} {f['opponent'] or ''} {f['description'] or ''}".lower() or f['id'] in note_films or names & set(f['player_ids'])]
    return Response(items)


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsCoach])
def film_one(request, film_id):
    film = room()
    if request.method == 'GET':
        return guard(lambda: film.get_film(film_id))
    if request.method == 'PATCH':
        return guard(lambda: film.update_film(film_id, body(request), roster()))
    return guard(lambda: film.delete_film(film_id), 204)


@api_view(['POST'])
@permission_classes([IsCoach])
def upload(request, film_id):
    film = room()
    check = guard(lambda: film.get_film(film_id))
    if check.status_code != 200:
        return check
    film.files.mkdir(parents=True, exist_ok=True)
    tmp = Path(film.files) / f'.incoming-{film_id}-{os.getpid()}-{id(request)}'
    total = 0
    try:
        with tmp.open('wb') as out:
            while True:
                chunk = request._request.read(1024 * 1024)  # streamed: big game film is not held in memory
                if not chunk:
                    break
                total += len(chunk)
                if total > 20 * 1024 ** 3:
                    return Response({'detail': 'That video is larger than 20 GB.'}, status=413)
                out.write(chunk)
        return guard(lambda: film.store_upload_file(film_id, tmp, request.headers.get('x-filename', '')))
    finally:
        tmp.unlink(missing_ok=True)


@api_view(['POST'])
@permission_classes([IsCoach])
def convert(request, film_id):
    return guard(lambda: room().convert_to_mp4(film_id))


@api_view(['GET'])
def stream(request, film_id):
    """Coaches, or a player the film is shared with (checked again here, not only in the middleware)."""
    from features.models import Share
    user = request.user
    if user.role != 'coach' and str(film_id) not in Share.shared_with('film', user.player_id):
        return Response({'detail': 'Players cannot open this.'}, status=403)
    try:
        path = room().video_path(film_id)
    except KeyError as error:
        return Response({'detail': str(error.args[0])}, status=404)
    size = path.stat().st_size
    mime = MIME.get(path.suffix.lstrip('.').lower(), 'application/octet-stream')
    header = request.headers.get('range')
    if not header:
        response = FileResponse(open(path, 'rb'), content_type=mime)
        response['Accept-Ranges'] = 'bytes'
        return response
    match = re.fullmatch(r'bytes=(\d*)-(\d*)', header.strip())
    if not match or (not match.group(1) and not match.group(2)):
        return Response({'detail': 'Bad range.'}, status=416)
    if match.group(1):
        start = int(match.group(1))
        end = min(int(match.group(2)) if match.group(2) else size - 1, size - 1)
    else:
        start, end = max(0, size - int(match.group(2))), size - 1
    if start >= size or start > end:
        response = HttpResponse(status=416)
        response['Content-Range'] = f'bytes */{size}'
        return response

    def chunks():
        with path.open('rb') as handle:
            handle.seek(start)
            left = end - start + 1
            while left > 0:
                block = handle.read(min(1024 * 1024, left))
                if not block:
                    break
                left -= len(block)
                yield block
    response = StreamingHttpResponse(chunks(), status=206, content_type=mime)
    response['Content-Range'] = f'bytes {start}-{end}/{size}'
    response['Accept-Ranges'] = 'bytes'
    response['Content-Length'] = str(end - start + 1)
    return response


# ---------- clips, cut-ups, playlists ----------
@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def film_clips(request, film_id):
    film = room()
    if request.method == 'POST':
        return guard(lambda: film.create_clip(film_id, body(request), roster()), 201)
    return guard(lambda: (film.get_film(film_id), film.clips(film_id))[1])


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsCoach])
def clip(request, clip_id):
    if request.method == 'PATCH':
        return guard(lambda: room().update_clip(clip_id, body(request), roster()))
    return guard(lambda: room().delete_clip(clip_id), 204)


@api_view(['GET'])
@permission_classes([IsCoach])
def cutup(request):
    allowed = ('quarter', 'down', 'distance', 'field_zone', 'hash', 'play_type', 'player_id', 'position', 'tag', 'ungraded', 'search')
    filters = {k: v for k, v in request.GET.items() if k in allowed and v}
    return guard(lambda: room().clips(filters=filters))


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def playlists(request):
    if request.method == 'POST':
        return guard(lambda: room().save_playlist(body(request)), 201)
    return Response(room().playlists())


@api_view(['PUT', 'DELETE'])
@permission_classes([IsCoach])
def playlist(request, playlist_id):
    if request.method == 'PUT':
        return guard(lambda: room().save_playlist(body(request), playlist_id))
    return guard(lambda: room().delete_playlist(playlist_id), 204)


# ---------- notes at a time ----------
@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def film_notes(request, film_id):
    film = room()
    if request.method == 'POST':
        return guard(lambda: film.create_film_note(film_id, body(request), roster()), 201)
    return guard(lambda: (film.get_film(film_id), film.film_notes(film_id))[1])


@api_view(['GET'])
@permission_classes([IsCoach])
def all_notes(request):
    return Response(room().film_notes(player_id=request.GET.get('player_id') or None))


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsCoach])
def film_note(request, note_id):
    if request.method == 'PATCH':
        return guard(lambda: room().update_film_note(note_id, body(request), roster()))
    return guard(lambda: room().delete_film_note(note_id), 204)


@api_view(['POST'])
@permission_classes([IsCoach])
def homework_draft(request, note_id):
    """Builds a DRAFT for the existing review screen. Nothing is saved here."""
    data = body(request)

    def build():
        note = room().get_film_note(note_id)
        if not note['player_ids']:
            raise ValueError('Pick the player(s) this note is about first.')
        today = date.today().isoformat()
        due = data.get('due_date') or None
        if due:
            date.fromisoformat(due)
            if due < today:
                raise ValueError('The due date must be today or later.')
        task = (data.get('task') or note['text']).strip()[:1000]
        meeting_note = f"{note['text']}\n\n(Film: {note['film_title']} at {mmss(note['t_seconds'])})"
        attendees = note['player_ids']
        players = DEMO['players']
        meeting = {'title': f"Film: {note['film_title']}"[:160], 'date': today, 'note': meeting_note,
                   'meeting_type': 'team' if {x['id'] for x in players if x.get('active', True)} <= set(attendees) else 'group' if len(attendees) > 1 else 'individual',
                   'attendees': attendees}
        items = [{'schema_version': 2, 'player_id': p, 'scope': 'player', 'kind': 'action', 'text': task, 'topic': None, 'skill': None,
                  'tags': note['tags'][:3], 'quote': note['text'], 'due_date': due, 'deadline_text': None, 'confidence': 'high',
                  'mention': next(x['name'] for x in players if x['id'] == p), 'match_method': 'full_name', 'sensitive': False,
                  'film_note_id': note_id, 'warnings': [f"From film note at {mmss(note['t_seconds'])}. Check the player, homework and date."]}
                 for p in attendees]
        return {'meeting': meeting, 'items': items}
    return guard(build)


@api_view(['POST'])
@permission_classes([IsCoach])
def recap(request, film_id):
    data = body(request)

    def run():
        film = room()
        f = film.get_film(film_id)
        notes = film.film_notes(film_id)
        if not notes:
            raise ValueError('Add notes at a time first. The recap reads your notes, not the video.')
        if body_mode(data) == 'demo':
            result, origin = demo_film_recap(notes), 'demo'
        else:
            with feature('Film recap', request.user):
                result = aivana_notes.film_recap(f['title'], [{'time': mmss(n['t_seconds']), 'text': n['text'], 'players': n['player_ids'], 'tags': n['tags'], 'tone': n['tone']} for n in notes], DEMO['players'])
            origin = 'aivana'
        return {**result, 'origin': origin, 'label': 'From your notes, not from the video'}
    return guard(run)


# ---------- quick grade ----------
@api_view(['PUT', 'DELETE'])
@permission_classes([IsCoach])
def grade(request, clip_id, player_id):
    if request.method == 'PUT':
        return guard(lambda: room().set_grade(clip_id, player_id, body(request), roster()))
    room().delete_grade(clip_id, player_id)
    return Response(status=204)


@api_view(['POST'])
@permission_classes([IsCoach])
def bulk(request, clip_id):
    data = body(request)
    return guard(lambda: room().bulk_grade(clip_id, data.get('player_ids'), roster(), keep_existing=data.get('keep_existing', True)))


@api_view(['GET'])
@permission_classes([IsCoach])
def clip_grades(request, clip_id):
    return Response(room().grades(clip_id=clip_id))


@api_view(['GET'])
@permission_classes([IsCoach])
def grade_summary(request, film_id):
    film = room()
    return guard(lambda: (film.get_film(film_id), film.film_summary(film_id))[1])


@api_view(['PUT'])
@permission_classes([IsCoach])
def written_summary(request, film_id, player_id):
    return guard(lambda: room().save_written_summary(film_id, player_id, body(request), roster()))


@api_view(['GET'])
@permission_classes([IsCoach])
def player_film(request, player_id):
    if player_id not in roster():
        return Response({'detail': 'Player not found.'}, status=404)
    film = room()
    return Response({**film.player_film_summary(player_id), 'notes': film.film_notes(player_id=player_id), 'diagrams': film.list_diagrams(player_id=player_id)})


# ---------- diagrams ----------
def meeting_ids():
    return {m['id'] for m in meetings()}


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def diagrams(request):
    if request.method == 'POST':
        return guard(lambda: room().save_diagram(body(request), roster(), meeting_ids()), 201)
    q = request.GET
    as_int = lambda v: int(v) if v not in (None, '') else None  # noqa: E731
    try:
        return Response(room().list_diagrams(q.get('meeting_id') or None, as_int(q.get('film_id')), as_int(q.get('note_id')), q.get('player_id') or None))
    except ValueError:
        return Response({'detail': 'film_id and note_id are numbers.'}, status=422)


@api_view(['GET', 'PUT', 'DELETE'])
@permission_classes([IsCoach])
def diagram(request, diagram_id):
    if request.method == 'GET':
        return guard(lambda: room().get_diagram(diagram_id))
    if request.method == 'PUT':
        return guard(lambda: room().save_diagram(body(request), roster(), meeting_ids(), diagram_id))
    return guard(lambda: room().delete_diagram(diagram_id), 204)


@api_view(['GET'])
@permission_classes([IsCoach])
def diagram_image(request, diagram_id, kind):
    if kind not in ('preview', 'background'):
        return Response({'detail': 'Not found.'}, status=404)
    try:
        path = room().diagram_file(diagram_id, kind)
    except KeyError as error:
        return Response({'detail': str(error.args[0])}, status=404)
    response = FileResponse(open(path, 'rb'), content_type='image/png' if path.suffix == '.png' else 'image/jpeg')
    response['Cache-Control'] = 'no-cache'
    return response


# ---------- skill checks, next game, watch list ----------
@api_view(['GET', 'PUT'])
@permission_classes([IsCoach])
def position_skills(request, position):
    if request.method == 'PUT':
        return guard(lambda: room().set_position_skills(position, body(request).get('skills')))
    return Response(room().position_skills(position))


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def skill_checks(request, player_id):
    if request.method == 'POST':
        return guard(lambda: room().add_skill_check(player_id, body(request), roster()), 201)
    if player_id not in roster():
        return Response({'detail': 'Player not found.'}, status=404)
    return Response(room().skill_checks(player_id))


@api_view(['DELETE'])
@permission_classes([IsCoach])
def delete_check(request, check_id):
    return guard(lambda: room().delete_skill_check(check_id), 204)


@api_view(['GET'])
@permission_classes([IsCoach])
def get_next_game(request):
    from schedule import service as schedule_service
    now = datetime.now()
    occ = expand_events(schedule_service.list_events(), now.date().isoformat(), (now.date() + timedelta(days=120)).isoformat())
    return Response(next_game(occ, now, logic.homework(meetings(), DEMO['players']), room().list_films(), request.GET.get('player_id') or None) or {})


@api_view(['GET'])
@permission_classes([IsCoach])
def repeats(request):
    return Response(repeat_corrections(room().film_notes(), DEMO['players']))


# ---------- film packs ----------
@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def packs(request):
    if request.method == 'POST':
        return guard(lambda: room().create_pack(body(request), roster(), rooms()), 201)
    return Response(room().list_packs())


@api_view(['POST'])
@permission_classes([IsCoach])
def revoke(request, pack_id):
    return guard(lambda: room().revoke_pack(pack_id))


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def pack_view(request, token):
    return guard(lambda: room().open_pack(token, DEMO['players']))


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def pack_watched(request, token):
    return guard(lambda: (room().pack_watched(token), {'ok': True})[1])


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def pack_diagram(request, token, diagram_id):
    film = room()
    if not film.pack_diagram_ok(token, diagram_id):
        return Response({'detail': 'Not found.'}, status=404)
    try:
        path = film.diagram_file(diagram_id, 'preview')
    except KeyError:
        return Response({'detail': 'Not found.'}, status=404)
    return FileResponse(open(path, 'rb'), content_type='image/png')
