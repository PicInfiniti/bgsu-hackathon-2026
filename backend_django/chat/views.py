"""Chat API (/api/chat/...), same addresses and JSON as the FastAPI version. Every view checks membership."""
import os

from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach

from . import service
from .live import MAX_CALL, calls, ping_members
from .service import ChatError
from .models import Report


def run(fn):
    try:
        return fn(), None
    except ChatError as error:
        return None, Response({'detail': str(error)}, status=error.status)


def data(request):
    return request.data if isinstance(request.data, dict) else {}


def attachment_for(user, raw):
    """A film or strategy board the sender can open: coaches any; players only what is shared with them."""
    if raw in (None, {}):
        return None, None
    if not isinstance(raw, dict) or raw.get('kind') not in ('film', 'strategy'):
        return None, Response({'detail': 'Share a film or a strategy board.'}, status=422)
    from boards import service as board_service
    from ai.adapters import film_room
    from features.models import Share
    item_id = str(raw.get('id'))
    if user.role != 'coach' and item_id not in Share.shared_with(raw['kind'], user.player_id):
        return None, Response({'detail': 'You can only share film or boards you can open.'}, status=403)
    if raw['kind'] == 'film':
        found = next((f for f in film_room().list_films() if str(f['id']) == item_id), None)
    else:
        found = next((b for b in board_service.list_boards() if b['id'] == item_id), None)
    if not found:
        return None, Response({'detail': 'That item no longer exists.'}, status=404)
    return {'kind': raw['kind'], 'id': item_id, 'title': found['title']}, None


@api_view(['GET'])
def call_config(request):
    """ICE servers for calls. Empty by default: on this computer or the same network no outside server is used."""
    servers = []
    stun = [u.strip() for u in os.environ.get('CALL_STUN_URLS', '').split(',') if u.strip()]
    if stun:
        servers.append({'urls': stun})
    if os.environ.get('CALL_TURN_URL'):
        servers.append({'urls': os.environ['CALL_TURN_URL'], 'username': os.environ.get('CALL_TURN_USERNAME', ''),
                        'credential': os.environ.get('CALL_TURN_PASSWORD', '')})
    from accounts import demo
    if demo.on():
        return Response({'ice_servers': [], 'max_people': MAX_CALL, 'disabled': demo.CALLS_OFF})
    return Response({'ice_servers': servers, 'max_people': MAX_CALL})


@api_view(['GET'])
def people(request):
    return Response(service.people(request.user))


@api_view(['GET'])
def chats(request):
    return Response([{**c, 'call': calls.public(c['id'])} for c in service.chats(request.user)])


@api_view(['GET'])
def unread(request):
    return Response({'unread': sum(c['unread'] for c in service.chats(request.user))})


@api_view(['POST'])
def direct(request):
    result, error = run(lambda: service.open_direct(request.user, data(request).get('user_id')))
    if error:
        return error
    ping_members(result['id'])
    return Response(result, status=201)


@api_view(['POST'])
def groups(request):
    body = data(request)
    result, error = run(lambda: service.create_group(request.user, body.get('name'), body.get('member_ids')))
    if error:
        return error
    ping_members(result['id'])
    return Response(result, status=201)


@api_view(['GET', 'PATCH'])
def one(request, chat_id):
    if request.method == 'PATCH':
        result, error = run(lambda: service.rename(request.user, chat_id, data(request).get('name')))
        if error:
            return error
        ping_members(chat_id)
        return Response(result)
    result, error = run(lambda: service.summary(request.user, chat_id))
    return error or Response({**result, 'call': calls.public(chat_id)})


@api_view(['POST'])
def add_members(request, chat_id):
    result, error = run(lambda: service.add_members(request.user, chat_id, data(request).get('member_ids')))
    if error:
        return error
    ping_members(chat_id)
    return Response(result)


@api_view(['DELETE'])
def remove_member(request, chat_id, user_id):
    before = service.member_ids(chat_id) if service.is_member(chat_id, request.user.id) else []
    _, error = run(lambda: service.remove_member(request.user, chat_id, user_id))
    if error:
        return error
    ping_members(chat_id, before)
    return Response(status=204)


@api_view(['GET', 'POST'])
def messages(request, chat_id):
    if request.method == 'GET':
        after = request.GET.get('after') or 0
        result, error = run(lambda: service.messages(request.user, chat_id, int(after) if str(after).isdigit() else 0))
        return error or Response(result)
    if not service.is_member(chat_id, request.user.id):
        return Response({'detail': 'You are not in this chat.'}, status=403)
    body = data(request)
    att, error = attachment_for(request.user, body.get('attachment'))
    if error:
        return error
    message_id, error = run(lambda: service.send(request.user, chat_id, body.get('text'), att))
    if error:
        return error
    ping_members(chat_id)
    return Response({'id': message_id}, status=201)


@api_view(['DELETE'])
def delete(request, message_id):
    chat_id, error = run(lambda: service.delete(request.user, message_id))
    if error:
        return error
    ping_members(chat_id)
    return Response(status=204)


@api_view(['POST'])
def report(request, message_id):
    _, error = run(lambda: service.report(request.user, message_id, data(request).get('reason') or ''))
    return error or Response({'ok': True}, status=201)


@api_view(['POST'])
def block(request, user_id):
    on = data(request).get('blocked', True) is not False
    _, error = run(lambda: service.block(request.user, user_id, on))
    return error or Response({'blocked': on})


@api_view(['GET'])
def shareable(request):
    from boards import service as board_service
    from ai.adapters import film_room
    from features.models import Share
    me = request.user
    films = [{'kind': 'film', 'id': str(f['id']), 'title': f['title']} for f in film_room().list_films()]
    boards = [{'kind': 'strategy', 'id': b['id'], 'title': b['title']} for b in board_service.list_boards()]
    if me.role != 'coach':
        films = [f for f in films if f['id'] in Share.shared_with('film', me.player_id)]
        boards = [b for b in boards if b['id'] in Share.shared_with('strategy', me.player_id)]
    return Response(films + boards)


@api_view(['GET'])
@permission_classes([IsCoach])
def reports(request):
    return Response(service.reports(request.user))


@api_view(['POST'])
@permission_classes([IsCoach])
def resolve(request, report_id):
    Report.objects.filter(id=report_id, message__chat__members__user__team_id=request.user.team_id).update(resolved=True)
    return Response({'ok': True})

