"""Schedule rules on Django models, ported from backend/notebook.py (events, sample week, who played).
Validation, repeat expansion and .ics building are the same pure functions as before."""
import re
from datetime import date, timedelta

from django.db import transaction

from backend.notebook import now_iso, validate_event

from .models import Event, GameList, GamePlayer


def list_events():
    return [e.as_dict() for e in Event.objects.all()]


def get_event(event_id):
    e = Event.objects.filter(id=event_id).first()
    if e is None:
        raise KeyError('Event not found.')
    return e.as_dict()


def create_event(raw):
    event = validate_event(raw)
    if event['type'] == 'game' and not event.get('opponent'):
        match = re.search(r'\b(?:vs\.?|at|@)\s+(.+)$', event['title'])
        event['opponent'] = match.group(1).strip()[:80] if match else None
        if match and not event.get('home_away'):
            event['home_away'] = 'away' if re.search(r'\b(?:at|@)\s', event['title']) else 'home'
    keep = ('type', 'title', 'start_at', 'duration_min', 'audience', 'note', 'repeat_weekly', 'repeat_until', 'meeting_id',
            'opponent', 'home_away', 'location', 'focus', 'todo')
    fields = {k: event.get(k) for k in keep}
    fields['todo'] = fields['todo'] or 0
    e = Event.objects.create(**fields, created_at=now_iso())
    return e.as_dict()


def update_event(event_id, raw):
    changes = validate_event(raw, partial=True)
    get_event(event_id)
    if changes:
        Event.objects.filter(id=event_id).update(**changes)
    return get_event(event_id)


def delete_event(event_id):
    get_event(event_id)
    Event.objects.filter(id=event_id).delete()


def seed_schedule(today=None):
    """Synthetic sample game week, installed once (only when there are no events yet)."""
    if Event.objects.exists():
        return 0
    base = today or date.today()
    monday = base - timedelta(days=base.weekday())
    saturday = monday + timedelta(days=5)
    samples = [
        ('practice', 'Practice (pads)', monday + timedelta(days=1), '15:30', 120, 'team', True),
        ('practice', 'Practice (shells)', monday + timedelta(days=2), '15:30', 120, 'team', True),
        ('practice', 'Practice (helmets)', monday + timedelta(days=3), '15:30', 90, 'team', True),
        ('film', 'Film: opponent install', monday, '14:00', 60, 'team', True),
        ('lift', 'Lift', monday + timedelta(days=1), '07:00', 60, 'team', True),
        ('walkthrough', 'Walk-through', monday + timedelta(days=4), '15:00', 45, 'team', True),
        ('film', 'DB coverage film', monday + timedelta(days=2), '13:00', 45, 'group:DB', False),
        ('meeting', 'Receivers position room', monday + timedelta(days=3), '13:30', 30, 'group:WR', False),
        ('game', 'Game day · vs. North', saturday, '13:00', 180, 'team', False),
        ('other', 'Travel: bus leaves', saturday + timedelta(days=7), '08:30', 30, 'team', False),
        ('game', 'Game day · at Lakeside', saturday + timedelta(days=7), '13:00', 180, 'team', False),
    ]
    for kind, title, day, clock, length, audience, repeat in samples:
        create_event({'type': kind, 'title': title, 'start_at': f'{day.isoformat()}T{clock}', 'duration_min': length,
                      'audience': audience, 'repeat_weekly': repeat, 'note': None})
    return len(samples)


def game_list(event_id, game_date):
    event = get_event(event_id)
    if event['type'] != 'game':
        raise ValueError('Only official games keep a played list.')
    date.fromisoformat(game_date)
    saved = GameList.objects.filter(event_id=event_id, game_date=game_date).first()
    ids = sorted(GamePlayer.objects.filter(event_id=event_id, game_date=game_date).values_list('player_id', flat=True))
    return {'event_id': event_id, 'game_date': game_date, 'saved_at': saved.saved_at if saved else None, 'player_ids': ids}


def save_game_list(event_id, game_date, player_ids, roster_ids):
    game_list(event_id, game_date)
    if not isinstance(player_ids, list) or any(p not in roster_ids for p in player_ids):
        raise ValueError('Tick players from the roster.')
    with transaction.atomic():
        GamePlayer.objects.filter(event_id=event_id, game_date=game_date).delete()
        GamePlayer.objects.bulk_create([GamePlayer(event_id=event_id, game_date=game_date, player_id=p) for p in dict.fromkeys(player_ids)])
        GameList.objects.update_or_create(event_id=event_id, game_date=game_date, defaults={'saved_at': now_iso()})
    return game_list(event_id, game_date)


def games_played(player_id, active_since=None):
    """'Games played N of M' over official games with a saved list. None when no list was saved."""
    lists = [(g.event_id, g.game_date) for g in GameList.objects.filter(event__type='game')]
    played = set(GamePlayer.objects.filter(player_id=player_id).values_list('event_id', 'game_date'))
    if active_since:
        lists = [r for r in lists if r[1] >= active_since]
    if not lists:
        return None
    return {'played': sum(1 for r in lists if r in played), 'of': len(lists)}


METHODS = ('list_events', 'get_event', 'create_event', 'update_event', 'delete_event', 'seed_schedule', 'game_list', 'save_game_list', 'games_played')


def take_over(notebook):
    """Areas not moved yet call these through the old notebook object: point them at the Django models."""
    import sys
    module = sys.modules[__name__]
    for name in METHODS:
        setattr(notebook, name, getattr(module, name))
