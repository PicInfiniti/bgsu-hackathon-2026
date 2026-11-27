"""Importing the FastAPI database: read from a copy, accounts keep their passwords (then become Argon2),
links, sharing, player notes and chats come across, and the source file is not changed."""
import hashlib
import tempfile
from pathlib import Path

import pytest
from django.core.management import call_command

from accounts.models import User, email_key
from chat import service as chat_service

pytestmark = pytest.mark.django_db(transaction=True)


def fastapi_db():
    from backend.auth import DEMO_PASSWORD, Accounts
    from backend.chat import Chat, seed_demo
    path = Path(tempfile.mkdtemp()) / 'coach.sqlite3'
    accounts = Accounts(path)
    accounts.seed_demo()
    accounts.create_user('walk.on@bgsu.edu', 'a-long-password', 'player', 'p09', 'Walk On')
    accounts.set_share('film', '3', 'team', {'p09'})
    accounts.save_note('p09', 'My private plan')
    seed_demo(Chat(accounts), accounts)
    from backend.roster import Roster
    Roster(path).update('p03', {'last_name': 'Imported'})
    from backend.notebook import Notebook
    nb = Notebook(path)
    game = nb.create_event({'type': 'game', 'title': 'vs Imported', 'start_at': '2026-11-07T15:30'})
    nb.save_game_list(game['id'], '2026-11-07', ['p03'], {'p03'})
    nb.create_note({'notebook': 'personal', 'title': 'Imported note', 'body': 'From the FastAPI version'})
    from backend.core import Store
    Store(path).seed_pack()
    from backend.film import FilmRoom as OldFilmRoom
    old = OldFilmRoom(path, Path(tempfile.mkdtemp()))
    f = old.create_film({'title': 'Imported film', 'source_type': 'link', 'url': 'https://youtu.be/dQw4w9WgXcQ', 'film_date': '2026-11-20', 'kind': 'game'}, {'p03'})
    old.create_film_note(f['id'], {'t_seconds': 4, 'text': 'Imported film note', 'player_ids': ['p03']}, {'p03'})
    from backend import strategy as old_strategy
    from tests_support import board_sample
    old_strategy.save_board(Store(path), {**board_sample(), 'title': 'Imported board'})
    Roster(Path(tempfile.mkdtemp()) / 'reset.sqlite3')  # leave the shared roster list as it was
    return path, DEMO_PASSWORD


def test_import_moves_accounts_links_shares_notes_and_chats_without_changing_the_source():
    source, demo_pw = fastapi_db()
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    call_command('import_fastapi_db', source=str(source))
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before  # untouched
    walk_on = User.objects.get(email_key=email_key('walk.on@bgsu.edu'))
    assert (walk_on.role, walk_on.player_id, walk_on.name) == ('player', 'p09', 'Walk On')
    assert walk_on.password.startswith('ffscrypt$')
    assert walk_on.check_password('a-long-password')                    # the old password still works...
    walk_on.refresh_from_db()
    assert walk_on.password.startswith('argon2')                        # ...and is now stored as Argon2
    assert not walk_on.check_password('wrong-password')
    from features.models import PlayerNote, Share
    assert Share.shared_with('film', 'p09') == {'3'}
    assert [n.body for n in PlayerNote.objects.filter(player_id='p09')] == ['My private plan']
    jordan = User.objects.get(email_key=email_key('jordan.demo@bgsu.edu'))
    assert jordan.check_password(demo_pw)
    titles = sorted(c['title'] for c in chat_service.chats(jordan))
    assert titles == ['Demo Coach', 'Wide Receivers']
    group = next(c for c in chat_service.chats(jordan) if c['kind'] == 'group')
    assert [m['text'] for m in chat_service.messages(jordan, group['id'])][:1] == ['Film at 3:30 today. Bring your notebooks.']
    from roster.models import Player
    from roster import service as roster_service
    assert Player.objects.get(id='p03').last_name == 'Imported'
    assert roster_service.get('p03')['name'].endswith('Imported')
    Player.objects.all().delete()
    roster_service.apply()
    from schedule import service as schedule_service
    imported = next(e for e in schedule_service.list_events() if e['title'] == 'vs Imported')
    assert schedule_service.game_list(imported['id'], '2026-11-07')['player_ids'] == ['p03']
    from notes import service as notes_service
    from meetings import store as meeting_store
    assert [n['body'] for n in notes_service.list_notes() if n['title'] == 'Imported note'] == ['From the FastAPI version']
    assert len(meeting_store.all_meetings()) >= 2
    from django.conf import settings as dj
    from film.room import FilmRoom
    assert [n['text'] for n in FilmRoom(dj.FILM_DIR).film_notes(player_id='p03')] == ['Imported film note']
    from boards import service as board_service
    assert [b['title'] for b in board_service.list_boards()] == ['Imported board']
    coach = User.objects.get(email_key=email_key('coach.demo@bgsu.edu'))
    assert chat_service.open_direct(coach, jordan.id)['id'] in {c['id'] for c in chat_service.chats(jordan)}  # same 1-on-1, not a new one
