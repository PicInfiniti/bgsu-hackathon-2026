"""Roster API, same addresses and JSON as before. Coaches only (players see their own card at /api/me)."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach

from . import service


def ready():
    from features.bridge import legacy
    legacy()  # until every area is native, make sure the shared list is built in the right order


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def players(request):
    ready()
    if request.method == 'GET':
        return Response(service.players())
    try:
        player, warnings = service.create(request.data if isinstance(request.data, dict) else None)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    return Response({'player': player, 'warnings': warnings}, status=201)


@api_view(['PATCH'])
@permission_classes([IsCoach])
def player(request, player_id):
    ready()
    try:
        player, warnings = service.update(player_id, request.data if isinstance(request.data, dict) else {})
    except KeyError:
        return Response({'detail': 'Player not found.'}, status=404)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    return Response({'player': player, 'warnings': warnings})


@api_view(['POST'])
@permission_classes([IsCoach])
def next_season(request, player_id):
    ready()
    try:
        player, warnings = service.next_season(player_id)
    except KeyError:
        return Response({'detail': 'Player not found.'}, status=404)
    return Response({'player': player, 'warnings': warnings})
