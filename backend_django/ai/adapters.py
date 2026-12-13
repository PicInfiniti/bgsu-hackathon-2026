"""The Ask Aivana "brain" (backend/assistant_router.py) and the film answers read the coach's data through three small
objects. These give it the Django models, with the same method names it has always used."""
from types import SimpleNamespace

from django.conf import settings


def store():
    from meetings import store as m
    return SimpleNamespace(list=m.all_meetings, unsaved_runs=m.unsaved_runs)


def notebook():
    from notes import service as n
    from schedule import service as s
    return SimpleNamespace(list_events=s.list_events, list_notes=n.list_notes, get_note=n.get_note, settings=n.settings, set_summary=n.set_summary)


def film_room():
    from film.room import FilmRoom
    return FilmRoom(settings.FILM_DIR)


def sync_private_mode():
    """Private mode (default ON) lives in the coach's settings; the AI client reads it from here before any call."""
    from backend import security
    from notes import service as n
    from accounts import demo
    security.set_private_mode(True if demo.on() else n.settings()['privacy']['private_mode'])  # always on in the online demo
    return security.private_mode()
