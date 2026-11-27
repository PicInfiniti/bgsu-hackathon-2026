"""Strategy-board API on Django (same addresses and JSON). Coaches only; players see shared boards at /api/me/strategy."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach
from backend.strategy import StrategyConflict

from . import service


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def boards(request):
    if request.method == 'GET':
        return Response(service.list_boards())
    try:
        return Response(service.save_board(request.data if isinstance(request.data, dict) else None), status=201)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)


@api_view(['GET', 'PUT'])
@permission_classes([IsCoach])
def board(request, board_id):
    try:
        if request.method == 'GET':
            return Response(service.get_board(board_id))
        return Response(service.save_board(request.data if isinstance(request.data, dict) else None, board_id))
    except KeyError:
        return Response({'detail': 'Strategy board not found.'}, status=404)
    except StrategyConflict as error:
        return Response({'detail': str(error)}, status=409)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
