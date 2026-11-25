"""Native Django views: the player version (/api/me/...) and the coach's sharing (/api/team/shares).
Same URLs and JSON as the FastAPI version. Players only ever get their OWN, non-private items."""
from datetime import date, timedelta

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach, IsLinkedPlayer
from backend import strategy
from backend.core import DEMO
from backend.extraction import applies_to
from backend.extraction_schema import SENSITIVE_TOPICS
from backend.notebook import expand_events

from .bridge import legacy
from .models import Share, PlayerNote

TEAM_EVENT_TYPES = ('game', 'practice', 'scrimmage', 'film', 'lift', 'walkthrough')


def roster_ids():
    return {p['id'] for p in DEMO['players']}


def player_card(pid):
    p = next((p for p in DEMO['players'] if p['id'] == pid), None)
    return {k: p.get(k) for k in ('id', 'name', 'number', 'position', 'position_group')} if p else None


@api_view(['GET'])
@permission_classes([IsLinkedPlayer])
def me(request):
    return Response({'user': request.user.public(), 'player': player_card(request.user.player_id)})


@api_view(['GET'])
@permission_classes([IsLinkedPlayer])
def homework(request):
    pid, out = request.user.player_id, []
    for m in legacy().store.list():
        for i in m['items']:
            if i['kind'] != 'action' or not applies_to(i, pid) or i.get('sensitive') or i.get('topic') in SENSITIVE_TOPICS:
                continue
            out.append({'id': i['id'], 'meeting_id': m['id'], 'date': m['date'], 'text': i['text'], 'skill': i.get('skill'),
                        'due_date': i.get('due_date'), 'completed': bool(i.get('completed'))})
    return Response(sorted(out, key=lambda h: (h['completed'], h['due_date'] or '9999', h['date'])))


@api_view(['GET'])
@permission_classes([IsLinkedPlayer])
def calendar(request):
    first = request.GET.get('start') or date.today().isoformat()
    try:
        last = request.GET.get('end') or (date.fromisoformat(first) + timedelta(days=42)).isoformat()
        occ = expand_events(legacy().notebook.list_events(), first, last)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    keep = ('title', 'type', 'start_at', 'end_at', 'duration_min', 'location', 'opponent', 'home_away', 'date')
    return Response([{k: o.get(k) for k in keep if k in o} for o in occ if o.get('type') in TEAM_EVENT_TYPES])


def _note_body(request):
    body = request.data.get('body') if isinstance(request.data, dict) else None
    if not isinstance(body, str) or not body.strip() or len(body) > 5000:
        return None
    return body.strip()


@api_view(['GET', 'POST'])
@permission_classes([IsLinkedPlayer])
def notes(request):
    pid = request.user.player_id
    if request.method == 'POST':
        body = _note_body(request)
        if body is None:
            return Response({'detail': 'Write a note of up to 5000 characters.'}, status=422)
        return Response(PlayerNote.objects.create(player_id=pid, body=body).public(), status=201)
    return Response([n.public() for n in PlayerNote.objects.filter(player_id=pid).order_by('-updated_at')])


@api_view(['PUT', 'DELETE'])
@permission_classes([IsLinkedPlayer])
def note(request, note_id):
    found = PlayerNote.objects.filter(id=note_id, player_id=request.user.player_id).first()  # only your own
    if found is None:
        return Response({'detail': 'Note not found.'}, status=404)
    if request.method == 'DELETE':
        found.delete()
        return Response(status=204)
    body = _note_body(request)
    if body is None:
        return Response({'detail': 'Write a note of up to 5000 characters.'}, status=422)
    from django.utils import timezone
    found.body, found.updated_at = body, timezone.now()
    found.save()
    return Response(found.public())


@api_view(['GET'])
@permission_classes([IsLinkedPlayer])
def films(request):
    allowed = Share.shared_with('film', request.user.player_id)
    keep = ('id', 'title', 'film_date', 'source_type', 'link_kind', 'embed_id', 'playable', 'file_ext')
    return Response([{k: f.get(k) for k in keep} | ({'link': f.get('source_ref')} if f.get('source_type') == 'link' else {})
                     for f in legacy().film_room.list_films() if str(f['id']) in allowed])


@api_view(['GET'])
@permission_classes([IsLinkedPlayer])
def boards(request):
    allowed = Share.shared_with('strategy', request.user.player_id)
    return Response([b for b in strategy.list_boards(legacy().store) if b['id'] in allowed])


@api_view(['GET'])
@permission_classes([IsLinkedPlayer])
def board(request, board_id):
    if board_id not in Share.shared_with('strategy', request.user.player_id):
        return Response({'detail': 'Board not found.'}, status=404)
    return Response(strategy.get_board(legacy().store, board_id))


# --- coach: what is shared ------------------------------------------------
def _shares(kind):
    return {s.item_id: s.audience for s in Share.objects.filter(kind=kind)}


@api_view(['GET'])
@permission_classes([IsCoach])
def team_shares(request):
    main = legacy()
    return Response({'film': _shares('film'), 'strategy': _shares('strategy'),
                     'films': [{'id': str(f['id']), 'title': f['title'], 'date': f.get('film_date')} for f in main.film_room.list_films()],
                     'boards': [{'id': b['id'], 'title': b['title'], 'date': b.get('date')} for b in strategy.list_boards(main.store)]})


@api_view(['PUT'])
@permission_classes([IsCoach])
def share(request, kind, item_id):
    main = legacy()
    known = {'film': lambda: {str(f['id']) for f in main.film_room.list_films()}, 'strategy': lambda: {b['id'] for b in strategy.list_boards(main.store)}}
    if kind not in known:
        return Response({'detail': 'Unknown item type.'}, status=422)
    if item_id not in known[kind]():
        return Response({'detail': 'Item not found.'}, status=404)
    audience = request.data.get('audience') if isinstance(request.data, dict) else None
    if audience in (None, 'none', []):
        Share.objects.filter(kind=kind, item_id=item_id).delete()
        return Response({'audience': None})
    if audience != 'team':
        if not isinstance(audience, list) or not audience or any(p not in roster_ids() for p in audience):
            return Response({'detail': 'Share with the whole team or with players from the roster.'}, status=422)
        audience = sorted(set(audience))
    Share.objects.update_or_create(kind=kind, item_id=item_id, defaults={'audience': audience})
    return Response({'audience': audience})
