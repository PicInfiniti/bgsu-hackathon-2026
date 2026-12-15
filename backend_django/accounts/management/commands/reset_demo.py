"""Reset the online demo to fresh made-up data: python manage.py reset_demo

Runs at every start of the online demo (start.sh) and every night (falcon/asgi.py). It empties the database and
the film/note file folders, then seeds ONLY synthetic data: a made-up team and roster (data/demo.json), three demo
accounts on example.com addresses, the practice-pack meetings, a sample week, notes, a film with clips and notes
(no video file), a strategy board, chats and a player's private note. It never imports any other database.

Refuses to run unless DEMO_MODE=1, so it can never empty a real notebook.
"""
import os
import shutil
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


def _empty_folder(path):
    folder = Path(path)
    if folder.is_dir():
        for child in folder.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    folder.mkdir(parents=True, exist_ok=True)


def seed():
    from accounts import demo
    from accounts.models import Team, User
    from backend.core import DEMO
    from roster import service as roster
    from schedule.service import seed_schedule
    from meetings.store import seed_pack
    from notes import service as notes
    from boards import service as boards
    from features.models import PlayerNote, Share
    from chat.service import seed_demo as seed_chats
    from film.views import room

    team, _ = Team.objects.update_or_create(id=settings.TEAM_ID, defaults={'name': demo.DEMO_TEAM_NAME})
    accounts = {
        'coach': User.objects.create_user(demo.DEMO_EMAILS['coach'], _random(), 'coach', None, 'Coach Rivera', team=team),
        'jordan': User.objects.create_user(demo.DEMO_EMAILS['player'], _random(), 'player', 'p02', 'Jordan Ellis', team=team),
        'taylor': User.objects.create_user(demo.DEMO_EMAILS['taylor'], _random(), 'player', 'p06', 'Taylor Hayes', team=team),
    }
    roster.apply()  # the synthetic roster from data/demo.json
    seed_schedule()
    seed_pack()
    notes.update_settings({'team': {'name': demo.DEMO_TEAM_NAME}, 'privacy': {'private_mode': True, 'export_names': False},
                           'profile': {'name': 'Coach Rivera', 'role': 'Head coach', 'photo': None}})
    today = date.today().isoformat()
    for raw in (
        {'notebook': 'personal', 'title': 'Practice plan: red zone', 'note_date': today,
         'body': 'Install two red zone plays today. Walk-through at 3:30, team period at 4:10.\nRemind the receivers about hand placement on fades.'},
        {'notebook': 'team_strategy', 'title': 'Scout notes: made-up opponent', 'note_date': today,
         'body': 'They show cover 3 on early downs and bring pressure on third and long. Quick game and screens should work.'},
        {'notebook': 'player_meetings', 'title': '1-on-1 with Jordan Ellis', 'note_date': today, 'player_id': 'p02',
         'body': 'Talked about release off press coverage. Homework: watch the three clips from Tuesday and write one thing to fix.'},
    ):
        notes.create_note(raw)
    players = {p['id'] for p in DEMO['players']}
    film_room = room()
    film = film_room.create_film({'title': 'Practice film (no video in the online demo)', 'source_type': 'upload',
                                  'film_date': (date.today() - timedelta(days=2)).isoformat(), 'kind': 'practice',
                                  'player_ids': ['p02', 'p06']}, players)
    film_room.create_film_note(film['id'], {'t_seconds': 42, 'text': 'Good release off the line. Keep your eyes on the safety.',
                                            'tone': 'praise', 'player_ids': ['p02'], 'show_in_pack': True}, players)
    film_room.create_film_note(film['id'], {'t_seconds': 95, 'text': 'Late on the snap count here. Watch the ball, not the line.',
                                            'tone': 'improve', 'player_ids': ['p06'], 'show_in_pack': True}, players)
    from tests_support import board_sample
    board = boards.save_board({**board_sample(), 'title': 'Third down plan (made-up opponent)'})
    Share.objects.create(kind='film', item_id=str(film['id']), audience=['p02', 'p06'])
    Share.objects.create(kind='strategy', item_id=board['id'], audience='team')
    PlayerNote.objects.create(player_id='p02', body='Ask Coach about the hot route on blitz downs.')
    seed_chats((demo.DEMO_EMAILS['coach'], demo.DEMO_EMAILS['player'], demo.DEMO_EMAILS['taylor']))
    return accounts


def _random():
    import secrets
    return secrets.token_urlsafe(32)  # nobody signs in with a password in the demo: the demo buttons are the way in


class Command(BaseCommand):
    help = 'Empty the online demo and seed fresh made-up data (DEMO_MODE=1 only).'

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError('reset_demo only runs with DEMO_MODE=1. It empties the database.')
        # Second lock: only the demo container sets this (Dockerfile), so DEMO_MODE=1 on a laptop can never wipe a
        # real notebook or the film folder.
        if os.environ.get('DEMO_RESET_ALLOWED') != '1':
            raise CommandError('reset_demo empties the database and the film folder. It only runs inside the demo container '
                               '(DEMO_RESET_ALLOWED=1).')
        call_command('migrate', interactive=False, verbosity=0)
        call_command('flush', interactive=False, verbosity=0)
        _empty_folder(settings.FILM_DIR)
        _empty_folder(settings.NOTE_FILES_DIR)
        with transaction.atomic():
            seed()
        from accounts import sandbox
        if sandbox.enabled():
            sandbox.remove_all()       # every visitor's copy goes at each reset
            sandbox.build_template()   # new visitors start from the fresh made-up team
        self.stdout.write('Demo reset: made-up data only.')
