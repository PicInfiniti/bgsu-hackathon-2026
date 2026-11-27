"""Schedule API on Django (same addresses and JSON as before). Coaches only; players use /api/me/calendar."""
from datetime import date, datetime, timedelta

from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach
from backend import coach_logic as logic
from backend import schedule_tools as sched
from backend.core import DEMO
from backend.notebook import expand_events

from . import service


def meetings():
    from meetings import store
    return store.all_meetings()


def occurrences(start, end):
    return expand_events(service.list_events(), start, end)


def bad(error, status=422):
    return Response({'detail': str(error.args[0]) if isinstance(error, KeyError) and error.args else str(error)}, status=404 if isinstance(error, KeyError) else status)


def body(request):
    return request.data if isinstance(request.data, dict) else {}


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def events(request):
    if request.method == 'POST':
        try:
            return Response(service.create_event(body(request)), status=201)
        except ValueError as error:
            return bad(error)
    start, end = request.GET.get('from'), request.GET.get('to')
    if not start or not end:
        return Response({'detail': [{'msg': 'Field required', 'loc': ['query', 'from' if not start else 'to']}]}, status=422)
    try:
        from notes import service as notes_service
        today = date.today().isoformat()
        items = occurrences(start, end)
        all_meetings = meetings()
        notes = notes_service.list_notes()
        notes_by_meeting = {n['meeting_id']: n['id'] for n in notes if n.get('meeting_id')}
        for item in items:
            item['source'] = 'event'
            if item.get('meeting_id'):
                item['notes_saved'] = True
        saved = [{'source': 'meeting', 'type': 'meeting', 'id': m['id'], 'occurrence_id': f"meeting-{m['id']}", 'title': m['title'],
                  'date': m['date'], 'start_at': None, 'notes_saved': True, 'note_id': notes_by_meeting.get(m['id']),
                  'player_id': m['attendees'][0] if len(m['attendees']) == 1 else None, 'attendee_count': len(m['attendees'])}
                 for m in all_meetings if start <= m['date'] <= end]
        due = [{'source': 'homework', 'type': 'todo', **row, 'occurrence_id': f"hw-{row['id']}-{row['player_id']}", 'date': row['due_date'],
                'title': f"{row['player_name']}: {row['text']}", 'status': logic.homework_status(row, today)}
               for row in logic.homework(all_meetings, DEMO['players']) if row['due_date'] and start <= row['due_date'] <= end]
        for item in items:
            if item.get('todo'):  # coach to-do: an all-day item, not a timed event
                item.update(type='coach_todo', source='todo', start_at=None, done=bool(item.get('done_at')))
        return Response({'items': items + saved + due, 'today': today})
    except ValueError as error:
        return bad(error)


@api_view(['GET'])
@permission_classes([IsCoach])
def upcoming(request):
    try:
        limit = int(request.GET.get('limit', 3))
    except ValueError:
        return Response({'detail': 'limit must be a number.'}, status=422)
    now = datetime.now()
    items = [e for e in occurrences(now.date().isoformat(), (now.date() + timedelta(days=60)).isoformat())
             if datetime.fromisoformat(e['start_at']) + timedelta(minutes=e['duration_min']) >= now]
    return Response(items[:max(1, min(limit, 20))])


@api_view(['GET'])
@permission_classes([IsCoach])
def export_ics(request):
    start, end = request.GET.get('from'), request.GET.get('to')
    homework, names = request.GET.get('homework', '1') != '0', request.GET.get('names', '0') not in ('0', '')
    try:
        from notes import service as notes_service
        if not start or not end:
            first, last = sched.season_range(date.today(), notes_service.settings().get('season'))
            start, end = first.isoformat(), last.isoformat()
        else:
            date.fromisoformat(start)
            date.fromisoformat(end)
        rows = [r for r in logic.homework(meetings(), DEMO['players']) if r['due_date'] and start <= r['due_date'] <= end]
        ics = sched.build_range_ics(occurrences(start, end), rows, DEMO['players'], include_homework=homework, include_names=names)
    except ValueError as error:
        return bad(error)
    response = HttpResponse(ics, content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="falcon-schedule-{start}-to-{end}.ics"'
    return response


@api_view(['GET'])
@permission_classes([IsCoach])
def search(request):
    q, kind = request.GET.get('q', ''), request.GET.get('kind', 'all')
    try:
        today = date.today()
        if kind not in ('all', *sched.TYPE_GROUPS):
            raise ValueError('Unknown filter.')
        if len(q) > 120:
            raise ValueError('Search is limited to 120 characters.')
        all_meetings = meetings()
        occ = occurrences((today - timedelta(days=200)).isoformat(), today.isoformat()) + occurrences((today + timedelta(days=1)).isoformat(), (today + timedelta(days=200)).isoformat())
        items = sched.schedule_items(occ, logic.homework(all_meetings, DEMO['players']), all_meetings, DEMO['players'])
        return Response({**sched.search(items, q, kind, today.isoformat(), DEMO['players']),
                         'searched': [(today - timedelta(days=200)).isoformat(), (today + timedelta(days=200)).isoformat()]})
    except ValueError as error:
        return bad(error)


@api_view(['GET'])
@permission_classes([IsCoach])
def checklist(request):
    from backend.film import next_game
    now = datetime.now()
    today = now.date()
    occ = occurrences((today - timedelta(days=60)).isoformat(), (today + timedelta(days=60)).isoformat())
    game = next_game([e for e in occ if not e.get('todo')], now)
    todos = [e for e in occ if e.get('todo')]
    return Response({**sched.checklist(logic.homework(meetings(), DEMO['players']), todos, game, today.isoformat()), 'game': game})


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([IsCoach])
def event(request, event_id):
    try:
        if request.method == 'GET':
            return Response(service.get_event(event_id))
        if request.method == 'PATCH':
            return Response(service.update_event(event_id, body(request)))
        service.delete_event(event_id)
        return Response(status=204)
    except (ValueError, KeyError) as error:
        return bad(error)


@api_view(['GET', 'PUT'])
@permission_classes([IsCoach])
def played(request, event_id):
    try:
        if request.method == 'GET':
            return Response(service.game_list(event_id, request.GET.get('date') or ''))
        data = body(request)
        return Response(service.save_game_list(event_id, data.get('date'), data.get('player_ids'), {p['id'] for p in DEMO['players']}))
    except (ValueError, KeyError, TypeError) as error:
        return bad(ValueError(str(error)) if isinstance(error, TypeError) else error)
