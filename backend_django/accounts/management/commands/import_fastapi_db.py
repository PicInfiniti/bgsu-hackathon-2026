"""Import the FastAPI version's database into the Django version.

    python manage.py import_fastapi_db --source ..\\..\\salma-complete\\backend\\coach.sqlite3 [--source-key KEY] [--files DIR]

- The source file is never changed: it is copied to a temporary file first and read from the copy.
- Meetings, notes, schedule, film, strategy and roster tables are copied as they are (same schema).
- Accounts, invites, sharing, player notes and chat become Django rows (user ids are mapped).
- Encrypted values: decrypted with the source key (default: the same DATA_ENCRYPTION_KEY) and encrypted again with this
  app's key, so the import also works if the two versions use different keys. Nothing is printed.
- Passwords keep working: the FastAPI scrypt hashes are read by accounts.hashers and become Argon2 at the next sign-in.
- Run it on a fresh Django database (it replaces the reused tables' rows).
"""
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

PREFIX = 'enc:v1:'
REUSED_TABLES = ['strategy_boards']


class Command(BaseCommand):
    help = 'Import the FastAPI database (read from a copy) into the Django version.'

    def add_arguments(self, parser):
        parser.add_argument('--source', required=True, help='The FastAPI coach.sqlite3 (it is not changed).')
        parser.add_argument('--source-key', default=None, help='Only if the FastAPI version used a different DATA_ENCRYPTION_KEY.')
        parser.add_argument('--files', default=None, help='Optional: the FastAPI <db>_files folder with note photos, to copy.')

    def handle(self, *args, **opts):
        from backend.security import seal, unseal
        source = Path(opts['source'])
        if not source.is_file():
            raise CommandError(f'Not found: {source}')
        old_cipher = None
        if opts['source_key']:
            from cryptography.fernet import Fernet
            old_cipher = Fernet(opts['source_key'].encode())

        def recrypt(value):
            if not isinstance(value, str) or not value.startswith(PREFIX):
                return value
            plain = old_cipher.decrypt(value[len(PREFIX):].encode()).decode() if old_cipher else unseal(value)
            return seal(plain)

        def plain(value):
            if not isinstance(value, str) or not value.startswith(PREFIX):
                return value
            return old_cipher.decrypt(value[len(PREFIX):].encode()).decode() if old_cipher else unseal(value)

        tmp = Path(tempfile.mkdtemp(prefix='falcon-import-')) / 'source-copy.sqlite3'
        with sqlite3.connect(f'file:{source}?mode=ro', uri=True) as original, sqlite3.connect(tmp) as copy:
            original.backup(copy)  # a consistent copy, even while the FastAPI app is running; the original is opened read-only
        src = sqlite3.connect(tmp)
        src.row_factory = sqlite3.Row
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}

        from features.bridge import legacy, legacy_db_path
        legacy()  # make sure the reused tables exist in the target
        target = sqlite3.connect(legacy_db_path())
        counts = {}
        with target:
            target.execute('PRAGMA foreign_keys = OFF')
            for table in REUSED_TABLES:
                if table not in tables:
                    continue
                cols_src = [r[1] for r in src.execute(f'PRAGMA table_info({table})')]
                cols_dst = [r[1] for r in target.execute(f'PRAGMA table_info({table})')]
                cols = [c for c in cols_src if c in cols_dst]
                rows = src.execute(f'SELECT {", ".join(cols)} FROM {table}').fetchall()
                target.execute(f'DELETE FROM {table}')
                target.executemany(f'INSERT INTO {table} ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})',
                                   [tuple(recrypt(v) for v in row) for row in rows])
                counts[table] = len(rows)

        from accounts.models import Invite, Team, User, email_key
        from chat.models import Block, Chat, Member, Message, Report
        from features.models import PlayerNote, Share
        user_map = {}
        with transaction.atomic():
            team, _ = Team.objects.get_or_create(id=settings.TEAM_ID, defaults={'name': 'Falcons'})
            if 'users' in tables:
                for r in src.execute('SELECT * FROM users ORDER BY id'):
                    email = plain(r['email'])
                    user = User.objects.filter(email_key=email_key(email)).first()
                    if user is None:
                        user = User(email_key=email_key(email), email=email, team=team, role=r['role'])
                    user.name, user.role, user.player_id, user.is_active = plain(r['name']) or '', r['role'], r['player_id'], bool(r['active'])
                    user.is_staff = r['role'] == 'coach'
                    if r['password'].startswith('scrypt$'):
                        user.password = 'ffscrypt$' + r['password']
                    if user.player_id:  # one account per player: the imported link wins
                        User.objects.filter(player_id=user.player_id).exclude(pk=user.pk).update(player_id=None)
                    user.save()
                    user_map[r['id']] = user.id
                counts['users'] = len(user_map)
            if 'invites' in tables:
                from datetime import datetime
                for r in src.execute('SELECT * FROM invites'):
                    Invite.objects.update_or_create(code=r['code'], defaults={
                        'team': team, 'player_id': r['player_id'], 'created_by_id': user_map.get(r['created_by']),
                        'created_at': datetime.fromisoformat(r['created_at']), 'expires_at': datetime.fromisoformat(r['expires_at']),
                        'revoked': bool(r['revoked']), 'used_by_id': user_map.get(r['used_by'])})
            if 'players' in tables:  # the roster is a Django model now
                from roster.models import Player
                cols = {r[1] for r in src.execute('PRAGMA table_info(players)')}
                for r in src.execute('SELECT * FROM players'):
                    Player.objects.update_or_create(id=r['id'], defaults={
                        **{k: plain(r[k]) for k in ('first_name', 'last_name', 'nickname', 'photo')},
                        **{k: r[k] for k in ('number', 'position', 'position_group', 'season') if k in cols},
                        **{k: r[k] for k in ('class_year', 'height', 'weight') if k in cols}, 'active': bool(r['active'])})
                counts['players'] = Player.objects.count()
            if 'events' in tables:  # the schedule is Django models now
                from schedule.models import Event, GameList, GamePlayer
                Event.objects.all().delete()
                for r in src.execute('SELECT * FROM events ORDER BY id'):
                    row = {c: r[c] for c in Event.COLUMNS if c in r.keys()}
                    row.update(todo=row.get('todo') or 0, repeat_weekly=row.get('repeat_weekly') or 0, duration_min=row.get('duration_min') or 60)
                    Event.objects.create(**row)
                known = set(Event.objects.values_list('id', flat=True))
                if 'game_lists' in tables:
                    for r in src.execute('SELECT * FROM game_lists'):
                        if r['event_id'] in known:
                            GameList.objects.create(event_id=r['event_id'], game_date=r['game_date'], saved_at=r['saved_at'])
                if 'game_players' in tables:
                    for r in src.execute('SELECT * FROM game_players'):
                        if r['event_id'] in known:
                            GamePlayer.objects.get_or_create(event_id=r['event_id'], game_date=r['game_date'], player_id=r['player_id'])
                counts['events'] = len(known)
            # meetings, extraction drafts and review logs (Django models)
            from meetings.models import ExtractionRun, Meeting, RecordEdit
            from backend.security import load as load_json
            if 'meetings' in tables:
                Meeting.objects.all().delete()
                for r in src.execute('SELECT id, body FROM meetings'):
                    body = json.loads(plain(r['body'])) if r['body'].startswith(PREFIX) else load_json(r['body'])
                    Meeting.objects.create(id=r['id'], date=body['date'], source_note_id=body.get('source_note_id'), body=body)
                counts['meetings'] = Meeting.objects.count()
            if 'extraction_runs' in tables:
                ExtractionRun.objects.all().delete()
                for r in src.execute('SELECT * FROM extraction_runs'):
                    ExtractionRun.objects.create(id=r['id'], body=json.loads(plain(r['body'])), saved_meeting_id=r['saved_meeting_id'])
            if 'record_edits' in tables:
                RecordEdit.objects.all().delete()
                for r in src.execute('SELECT * FROM record_edits'):
                    RecordEdit.objects.create(id=r['id'], meeting_id=r['meeting_id'], extraction_id=r['extraction_id'], draft_id=r['draft_id'],
                                              change_type=r['change_type'], field_changes=json.loads(plain(r['field_changes'])))
            # the notebook (Django models)
            from notes.models import Folder, InkStroke, Note, NoteAttachment, NoteVersion, Notification, Setting
            if 'folders' in tables:
                Folder.objects.all().delete()
                for r in src.execute('SELECT * FROM folders'):
                    Folder.objects.create(id=r['id'], name=r['name'], archived_at=r['archived_at'], created_at=r['created_at'])
            if 'notes' in tables:
                Note.objects.all().delete()
                ncols = {c[1] for c in src.execute('PRAGMA table_info(notes)')}
                for r in src.execute('SELECT * FROM notes'):
                    get = lambda k: r[k] if k in ncols else None  # noqa: E731
                    Note.objects.create(id=r['id'], notebook=r['notebook'], title=plain(r['title']) or '', body=plain(r['body']) or '',
                                        input_method=r['input_method'] or 'type', meeting_id=r['meeting_id'],
                                        summary=json.loads(plain(r['summary_json'])) if r['summary_json'] else None,
                                        segments=json.loads(plain(get('segments_json'))) if get('segments_json') else None,
                                        note_date=r['note_date'], created_at=r['created_at'], updated_at=r['updated_at'],
                                        player_id=get('player_id'), folder_id=get('folder_id'))
                note_ids = set(Note.objects.values_list('id', flat=True))
                for table, make in (('note_versions', lambda r: NoteVersion(id=r['id'], note_id=r['note_id'], body=plain(r['body']) or '', created_at=r['created_at'], source=r['source'])),
                                    ('note_attachments', lambda r: NoteAttachment(id=r['id'], note_id=r['note_id'], kind=r['kind'], path=r['path'], created_at=r['created_at'])),
                                    ('ink_strokes', lambda r: InkStroke(id=r['id'], note_id=r['note_id'], seq=r['seq'], color=r['color'], points=json.loads(r['points_json'])))):
                    if table in tables:
                        for r in src.execute(f'SELECT * FROM {table}'):
                            if r['note_id'] in note_ids:
                                make(r).save()
                counts['notes'] = len(note_ids)
            if 'settings' in tables:
                for r in src.execute('SELECT key, value FROM settings'):
                    Setting.objects.update_or_create(key=r['key'], defaults={'value': json.loads(r['value'])})
            if 'notifications' in tables:
                Notification.objects.all().delete()
                for r in src.execute('SELECT * FROM notifications'):
                    Notification.objects.create(id=r['id'], key=r['key'], kind=r['kind'], text=r['text'] or '', link=r['link'] or '',
                                                created_at=r['created_at'] or '', read_at=r['read_at'])
            if 'films' in tables:  # the film room (Django models)
                import_film(src, tables, plain)
                from film.models import Film
                counts['films'] = Film.objects.count()
            if 'shares' in tables:
                for r in src.execute('SELECT * FROM shares'):
                    Share.objects.update_or_create(kind=r['kind'], item_id=r['item_id'], defaults={'audience': json.loads(r['audience'])})
            if 'player_notes' in tables:
                PlayerNote.objects.all().delete()
                for r in src.execute('SELECT * FROM player_notes'):
                    PlayerNote.objects.create(player_id=r['player_id'], body=plain(r['body']), updated_at=r['updated_at'])
            if 'chats' in tables:
                Chat.objects.all().delete()
                chat_map, msg_map = {}, {}
                for r in src.execute('SELECT * FROM chats ORDER BY id'):
                    chat_map[r['id']] = Chat.objects.create(kind=r['kind'], name=plain(r['name']) or '', direct_key=None,
                                                            created_by_id=user_map.get(r['created_by']), created_at=r['created_at']).id
                for r in src.execute('SELECT * FROM chat_messages ORDER BY id'):
                    if r['chat_id'] not in chat_map:
                        continue
                    msg_map[r['id']] = Message.objects.create(
                        chat_id=chat_map[r['chat_id']], user_id=user_map.get(r['user_id']), body=plain(r['body']) or '',
                        attachment=plain(r['attachment']) if 'attachment' in r.keys() else None, system=bool(r['system']) if 'system' in r.keys() else False,
                        deleted=bool(r['deleted']), created_at=r['created_at']).id
                remap = lambda old: max([v for k, v in msg_map.items() if k <= old], default=0)  # noqa: E731
                for r in src.execute('SELECT * FROM chat_members'):
                    if r['chat_id'] in chat_map and r['user_id'] in user_map:
                        Member.objects.create(chat_id=chat_map[r['chat_id']], user_id=user_map[r['user_id']], owner=bool(r['owner']),
                                              since_message=remap(r['since_message']), last_read=remap(r['last_read']))
                for chat in Chat.objects.filter(kind='direct'):  # rebuild the 1-on-1 keys with the new user ids
                    pair = sorted(Member.objects.filter(chat=chat).values_list('user_id', flat=True))
                    if len(pair) == 2:
                        chat.direct_key = f'{pair[0]}:{pair[1]}'
                        chat.save(update_fields=['direct_key'])
                for r in src.execute('SELECT * FROM chat_blocks'):
                    if r['user_id'] in user_map and r['blocked_id'] in user_map:
                        Block.objects.get_or_create(user_id=user_map[r['user_id']], blocked_id=user_map[r['blocked_id']])
                for r in src.execute('SELECT * FROM chat_reports'):
                    if r['message_id'] in msg_map:
                        Report.objects.create(message_id=msg_map[r['message_id']], reporter_id=user_map.get(r['reporter']), reason=plain(r['reason']) or '',
                                              created_at=r['created_at'], resolved=bool(r['resolved']))
                counts['chats'], counts['chat messages'] = len(chat_map), len(msg_map)
        src.close()
        from roster import service as roster_service
        roster_service.apply()
        if opts['files']:
            dest = legacy_db_path().with_name(legacy_db_path().stem + '_files')
            shutil.copytree(opts['files'], dest, dirs_exist_ok=True)
            counts['note files folder'] = 1
        shutil.rmtree(tmp.parent, ignore_errors=True)
        for name, n in counts.items():
            self.stdout.write(f'{name}: {n}')
        self.stdout.write(self.style.SUCCESS('Imported. The FastAPI database was not changed.'))


def import_film(src, tables, plain):
    from film.models import (Clip, DiagramPlayer, Film, FilmNote, FilmNotePlayer, FilmPack, FilmPlayer, FilmSummary, PlayDiagram, Playlist,
                             PlaylistClip, PositionSkill, QuickGrade, SkillCheck)
    for model in (Film, Playlist, PlayDiagram, FilmPack, SkillCheck, PositionSkill):
        model.objects.all().delete()

    def rows(table):
        return src.execute(f'SELECT * FROM {table}').fetchall() if table in tables else []
    for r in rows('films'):
        Film.objects.create(**{c: r[c] for c in Film.COLUMNS if c in r.keys()} | {'status': r['status'] or 'todo'})
    films = set(Film.objects.values_list('id', flat=True))
    for r in rows('film_players'):
        if r['film_id'] in films:
            FilmPlayer.objects.get_or_create(film_id=r['film_id'], player_id=r['player_id'])
    for r in rows('clips'):
        if r['film_id'] in films:
            Clip.objects.create(**{c: r[c] for c in Clip.COLUMNS}, tags=json.loads(r['tags_json'] or '[]'), player_ids=json.loads(r['player_ids_json'] or '[]'))
    clips = set(Clip.objects.values_list('id', flat=True))
    for r in rows('playlists'):
        Playlist.objects.create(id=r['id'], title=r['title'], kind=r['kind'], filter=json.loads(r['filter_json'] or 'null'), created_at=r['created_at'])
    for r in rows('playlist_clips'):
        if r['clip_id'] in clips:
            PlaylistClip.objects.create(playlist_id=r['playlist_id'], clip_id=r['clip_id'], sort=r['sort'])
    for r in rows('film_notes'):
        if r['film_id'] in films:
            FilmNote.objects.create(id=r['id'], film_id=r['film_id'], clip_id=r['clip_id'] if r['clip_id'] in clips else None, t_seconds=r['t_seconds'],
                                    text=plain(r['text']), tags=json.loads(r['tags_json'] or '[]'), tone=r['tone'], show_in_pack=bool(r['show_in_pack']),
                                    created_at=r['created_at'])
    notes = set(FilmNote.objects.values_list('id', flat=True))
    for r in rows('film_note_players'):
        if r['film_note_id'] in notes:
            FilmNotePlayer.objects.get_or_create(film_note_id=r['film_note_id'], player_id=r['player_id'])
    for r in rows('quick_grades'):
        if r['clip_id'] in clips:
            QuickGrade.objects.create(id=r['id'], clip_id=r['clip_id'], player_id=r['player_id'], result=r['result'], technique=r['technique'],
                                      effort=r['effort'], reason=r['reason'], created_at=r['created_at'])
    for r in rows('film_summaries'):
        if r['film_id'] in films:
            FilmSummary.objects.create(film_id=r['film_id'], player_id=r['player_id'], coaching_points=plain(r['coaching_points']),
                                       work_on=plain(r['work_on']), summary=plain(r['summary']), updated_at=r['updated_at'])
    for r in rows('play_diagrams'):
        PlayDiagram.objects.create(id=r['id'], title=r['title'], template=r['template'] or 'play', schema_version=r['schema_version'] or 1,
                                   drawing=json.loads(r['objects_json']), preview_png_path=r['preview_png_path'], background_path=r['background_path'],
                                   meeting_id=r['meeting_id'], note_id=r['note_id'], film_id=r['film_id'] if r['film_id'] in films else None,
                                   t_seconds=r['t_seconds'], remember=r['remember'], alt_text=r['alt_text'], tags=json.loads(r['tags_json'] or '[]'),
                                   created_at=r['created_at'], updated_at=r['updated_at'])
    diagrams = set(PlayDiagram.objects.values_list('id', flat=True))
    for r in rows('diagram_players'):
        if r['diagram_id'] in diagrams:
            DiagramPlayer.objects.get_or_create(diagram_id=r['diagram_id'], player_id=r['player_id'])
    for r in rows('position_skills'):
        PositionSkill.objects.get_or_create(position=r['position'], skill=r['skill'], defaults={'sort': r['sort']})
    for r in rows('skill_checks'):
        SkillCheck.objects.create(id=r['id'], player_id=r['player_id'], skill=r['skill'], score=r['score'], why=plain(r['why']) or '',
                                  source_kind=r['source_kind'], source_ref=r['source_ref'], check_date=r['check_date'], created_at=r['created_at'])
    for r in rows('film_packs'):
        FilmPack.objects.create(id=r['id'], token=r['token'], title=r['title'], audience_kind=r['audience_kind'], audience_ref=r['audience_ref'],
                                items=json.loads(r['items_json']), include_scores=bool(r['include_scores']), due_date=r['due_date'],
                                expires_at=r['expires_at'], revoked_at=r['revoked_at'], created_at=r['created_at'],
                                first_opened_at=r['first_opened_at'], last_opened_at=r['last_opened_at'], watched_at=r['watched_at'])
