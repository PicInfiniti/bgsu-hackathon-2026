"""Strategy-board rules on the Django model, ported from backend/strategy.py (same validation and JSON)."""
import uuid
from datetime import datetime, timezone

from django.db import transaction

from backend.strategy import StrategyConflict, validate_board

from .models import Board

SUMMARY = ('id', 'title', 'date', 'mode', 'opponent', 'updated_at', 'revision')


def list_boards():
    boards = [b.body for b in Board.objects.all()]
    return [{k: b[k] for k in SUMMARY} for b in sorted(boards, key=lambda b: b['updated_at'], reverse=True)]


def get_board(board_id):
    b = Board.objects.filter(id=board_id).first()
    if b is None:
        raise KeyError(board_id)
    return b.body


def save_board(raw, board_id=None):
    board = validate_board(raw)
    with transaction.atomic():
        revision = 1
        if board_id:
            old = Board.objects.select_for_update().filter(id=board_id).first()
            if old is None:
                raise KeyError(board_id)
            if type(raw.get('revision')) is not int or raw.get('revision') != old.revision:
                raise StrategyConflict('This board changed in another window. Save a copy or reload the saved board before updating it.')
            revision = old.revision + 1
        board.update(id=board_id or str(uuid.uuid4()), revision=revision, updated_at=datetime.now(timezone.utc).isoformat())
        Board.objects.update_or_create(id=board['id'], defaults={'body': board, 'revision': revision, 'updated_at': board['updated_at']})
    return board
