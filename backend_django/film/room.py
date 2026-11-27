"""The film room on Django models, ported method by method from backend/film.py (same rules, same JSON).
Pure helpers (link parsing, grade maths, drawing validation, next game) are the same functions as before."""
import json
import re
import secrets
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from django.db import transaction

from backend.film import (BROWSER_PLAYABLE, DEFAULT_SKILLS, FILM_KINDS, FILM_STATUS, GRADE_RESULTS, MAX_UPLOAD, PLAYLIST_KINDS, SCALE,
                          SENSITIVE_WORDS, TEACH_LIMIT, TONES, ConflictError, _is_iso, clean, clean_tags, grade_summary, parse_link,
                          skill_trend, sniff_video, validate_objects, video_ext)
from backend.notebook import now_iso, parse_data_url

from .models import (Clip, DiagramPlayer, Film, FilmNote, FilmNotePlayer, FilmPack, FilmPlayer, FilmSummary, PlayDiagram, Playlist,
                     PlaylistClip, PositionSkill, QuickGrade, SkillCheck)


def seed_position_skills():
    if not PositionSkill.objects.exists():
        PositionSkill.objects.bulk_create([PositionSkill(position=pos, skill=s, sort=n) for pos, skills in DEFAULT_SKILLS.items() for n, s in enumerate(skills)])


class FilmRoom:
    def __init__(self, files_dir):
        self.files = Path(files_dir)

    # ---------- films ----------
    def _film(self, film_id):
        f = Film.objects.filter(id=film_id).first()
        if f is None:
            raise KeyError('Film not found.')
        film = {c: getattr(f, c) for c in Film.COLUMNS}
        film['player_ids'] = list(f.players.values_list('player_id', flat=True))
        film['clip_count'] = f.clips.count()
        film['note_count'] = f.notes.count()
        film['graded_clips'] = QuickGrade.objects.filter(clip__film_id=film_id).values('clip_id').distinct().count()
        ext = (film['source_ref'] or '').rsplit('.', 1)[-1].lower() if film['source_type'] == 'upload' else ''
        film['playable'] = film['source_type'] == 'upload' and bool(film['source_ref']) and ext in BROWSER_PLAYABLE or film['link_kind'] in ('youtube', 'vimeo')
        film['file_ext'] = ext or None
        film['needs_convert'] = film['source_type'] == 'upload' and bool(film['source_ref']) and ext not in BROWSER_PLAYABLE
        return film

    def _film_fields(self, raw, roster, partial=False):
        out = {}
        if not partial or 'title' in raw:
            out['title'] = clean(raw.get('title'), 'Title', 160, required=True)
        if not partial or 'kind' in raw:
            if raw.get('kind') not in FILM_KINDS:
                raise ValueError('Kind is Game, Practice or Other.')
            out['kind'] = raw['kind']
        if not partial or 'film_date' in raw:
            out['film_date'] = date.fromisoformat(raw.get('film_date') or '').isoformat() if raw.get('film_date') else None
            if not out['film_date']:
                raise ValueError('Date is required.')
        for key, limit in (('opponent', 80), ('assigned_to', 80), ('description', 2000), ('meeting_id', 100)):
            if not partial or key in raw:
                out[key] = clean(raw.get(key), key.replace('_', ' ').capitalize(), limit)
        if 'status' in raw:
            if raw['status'] not in FILM_STATUS:
                raise ValueError('Status is To do, In progress or Done.')
            out['status'] = raw['status']
        if 'player_ids' in raw:
            ids = raw['player_ids'] or []
            if not isinstance(ids, list) or any(p not in roster for p in ids):
                raise ValueError('Choose players from the roster.')
            out['player_ids'] = list(dict.fromkeys(ids))
        return out

    def create_film(self, raw, roster):
        if not isinstance(raw, dict):
            raise ValueError('Film must be an object.')
        fields = self._film_fields(raw, roster)
        source = raw.get('source_type')
        if source == 'link':
            fields.update(parse_link(raw.get('url')))
        elif source == 'upload':
            fields.update(link_kind='file', embed_id=None, source_ref=None)
        else:
            raise ValueError('Choose Upload or Link.')
        players = fields.pop('player_ids', [])
        stamp = now_iso()
        with transaction.atomic():
            f = Film.objects.create(source_type=source, status='todo', created_at=stamp, updated_at=stamp,
                                    **{k: fields.get(k) for k in ('title', 'source_ref', 'link_kind', 'embed_id', 'kind', 'film_date', 'opponent',
                                                                  'meeting_id', 'assigned_to', 'description')})
            FilmPlayer.objects.bulk_create([FilmPlayer(film=f, player_id=p) for p in players])
        return self._film(f.id)

    def list_films(self):
        return [self._film(i) for i in Film.objects.order_by('-film_date', '-id').values_list('id', flat=True)]

    def get_film(self, film_id):
        return self._film(film_id)

    def update_film(self, film_id, raw, roster):
        fields = self._film_fields(raw, roster, partial=True)
        players = fields.pop('player_ids', None)
        self._film(film_id)
        with transaction.atomic():
            if fields:
                Film.objects.filter(id=film_id).update(**fields, updated_at=now_iso())
            if players is not None:
                FilmPlayer.objects.filter(film_id=film_id).delete()
                FilmPlayer.objects.bulk_create([FilmPlayer(film_id=film_id, player_id=p) for p in players])
        return self._film(film_id)

    def delete_film(self, film_id):
        film = self._film(film_id)
        with transaction.atomic():
            PlayDiagram.objects.filter(film_id=film_id).update(film=None, t_seconds=None)
            Film.objects.filter(id=film_id).delete()  # clips, grades, cut-up entries, notes, players and summaries go with it
        if film['source_type'] == 'upload' and film['source_ref']:
            (self.files / film['source_ref']).unlink(missing_ok=True)

    def _set_video(self, film_id, name, size):
        Film.objects.filter(id=film_id).update(source_ref=name, size_bytes=size, updated_at=now_iso())

    def store_upload(self, film_id, chunks, filename=''):
        """chunks: iterable of bytes. Any video type is kept; size is only limited by MAX_UPLOAD."""
        film = self.get_film(film_id)
        if film['source_type'] != 'upload':
            raise ValueError('This film is a link, not an upload.')
        ext = video_ext(filename)
        self.files.mkdir(parents=True, exist_ok=True)
        tmp = self.files / f'{uuid.uuid4().hex}.part'
        size, first = 0, True
        try:
            with tmp.open('wb') as out:
                for chunk in chunks:
                    if not chunk:
                        continue
                    if first:
                        first = False
                        ext = ext or sniff_video(chunk[:16])
                        if not ext:
                            raise ValueError('That file does not look like a video.')
                    size += len(chunk)
                    if size > MAX_UPLOAD:
                        raise ValueError('That video is larger than 20 GB.')
                    out.write(chunk)
            if not size:
                raise ValueError('The video file is empty.')
            name = f'{uuid.uuid4()}.{ext}'
            tmp.replace(self.files / name)
        finally:
            tmp.unlink(missing_ok=True)
        if film['source_ref']:
            (self.files / film['source_ref']).unlink(missing_ok=True)
        self._set_video(film_id, name, size)
        return self.get_film(film_id)

    def store_upload_file(self, film_id, path, filename=''):
        """Move an already-streamed temp file into place (no second copy of big films)."""
        film = self.get_film(film_id)
        if film['source_type'] != 'upload':
            raise ValueError('This film is a link, not an upload.')
        path = Path(path)
        size = path.stat().st_size
        if not size:
            raise ValueError('The video file is empty.')
        if size > MAX_UPLOAD:
            raise ValueError('That video is larger than 20 GB.')
        with path.open('rb') as handle:
            head = handle.read(16)
        ext = video_ext(filename) or sniff_video(head)
        if not ext:
            raise ValueError('That file does not look like a video.')
        name = f'{uuid.uuid4()}.{ext}'
        self.files.mkdir(parents=True, exist_ok=True)
        path.replace(self.files / name)
        if film['source_ref']:
            (self.files / film['source_ref']).unlink(missing_ok=True)
        self._set_video(film_id, name, size)
        return self.get_film(film_id)

    def convert_to_mp4(self, film_id):
        """Optional: needs ffmpeg on this computer. Keeps the original until conversion succeeds."""
        import shutil
        import subprocess
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg:
            raise ValueError("This video format can't play in the browser. Convert it to MP4 to watch it here (ffmpeg is not installed on this computer).")
        source = self.video_path(film_id)
        target = self.files / f'{uuid.uuid4()}.mp4'
        result = subprocess.run([ffmpeg, '-y', '-i', str(source), '-c:v', 'libx264', '-preset', 'veryfast', '-c:a', 'aac', '-movflags', '+faststart', str(target)],
                                capture_output=True, timeout=3600)
        if result.returncode or not target.is_file():
            target.unlink(missing_ok=True)
            raise ValueError('The conversion failed. Try exporting the video as MP4.')
        self._set_video(film_id, target.name, target.stat().st_size)
        source.unlink(missing_ok=True)
        return self.get_film(film_id)

    def video_path(self, film_id):
        film = self.get_film(film_id)
        if film['source_type'] != 'upload' or not film['source_ref']:
            raise KeyError('This film has no uploaded video.')
        path = (self.files / film['source_ref']).resolve()
        if path.parent != self.files.resolve() or not path.is_file():
            raise KeyError('Video file not found.')
        return path

    # ---------- clips ----------
    def _clip_fields(self, raw, roster, partial=False):
        out = {}
        for key in ('start_s', 'end_s'):
            if not partial or key in raw:
                value = raw.get(key)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 6 * 3600:
                    raise ValueError('Clip times must be seconds into the film.')
                out[key] = round(float(value), 2)
        checks = {'quarter': ('1', '2', '3', '4', 'OT'), 'hash': ('L', 'M', 'R')}
        for key in ('distance', 'field_zone', 'play_type'):  # open fields: suggestions only
            if key in raw:
                value = clean(str(raw.get(key)) if raw.get(key) not in (None, '') else None, key.replace('_', ' ').capitalize(), 40)
                out[key] = value.lower() if value else None
        for key, allowed in checks.items():
            if key in raw:
                value = raw.get(key) or None
                if value is not None and str(value) not in allowed:
                    raise ValueError(f'Choose a valid {key.replace("_", " ")}.')
                out[key] = str(value) if value is not None else None
        if 'down' in raw:
            down = raw.get('down')
            if down not in (None, '', 1, 2, 3, 4):
                raise ValueError('Down is 1 to 4.')
            out['down'] = down or None
        for key, limit in (('label', 120), ('formation', 60), ('result', 120)):
            if key in raw or not partial:
                out[key] = clean(raw.get(key), key.capitalize(), limit)
        if 'tags' in raw:
            out['tags'] = clean_tags(raw['tags'])
        if 'player_ids' in raw:
            ids = raw.get('player_ids') or []
            if not isinstance(ids, list) or any(p not in roster for p in ids):
                raise ValueError('Choose players from the roster.')
            out['player_ids'] = list(dict.fromkeys(ids))
        return out

    @staticmethod
    def _clip_row(c):
        return {**{k: getattr(c, k) for k in Clip.COLUMNS}, 'tags': c.tags or [], 'player_ids': c.player_ids or []}

    def create_clip(self, film_id, raw, roster):
        fields = self._clip_fields(raw, roster)
        if fields['end_s'] <= fields['start_s']:
            raise ValueError('The clip must end after it starts.')
        self._film(film_id)
        return self._clip_row(Clip.objects.create(film_id=film_id, created_at=now_iso(), **fields))

    def update_clip(self, clip_id, raw, roster):
        fields = self._clip_fields(raw, roster, partial=True)
        c = Clip.objects.filter(id=clip_id).first()
        if c is None:
            raise KeyError('Clip not found.')
        if fields.get('end_s', c.end_s) <= fields.get('start_s', c.start_s):
            raise ValueError('The clip must end after it starts.')
        for k, v in fields.items():
            setattr(c, k, v)
        c.save()
        return self._clip_row(c)

    def delete_clip(self, clip_id):
        if not Clip.objects.filter(id=clip_id).exists():
            raise KeyError('Clip not found.')
        Clip.objects.filter(id=clip_id).delete()  # grades and cut-up entries go with it; notes keep their time (clip set to none)

    def clips(self, film_id=None, filters=None):
        """Filters build an instant cut-up across films."""
        filters = filters or {}
        qs = Clip.objects.select_related('film').all()
        if film_id is not None:
            qs = qs.filter(film_id=film_id)
        for key in ('quarter', 'hash'):
            if filters.get(key):
                qs = qs.filter(**{key: str(filters[key])})
        for key in ('distance', 'field_zone', 'play_type'):
            if filters.get(key):
                qs = qs.filter(**{f'{key}__iexact': str(filters[key]).strip()})
        if filters.get('down'):
            qs = qs.filter(down=int(filters['down']))
        graded = set(QuickGrade.objects.values_list('clip_id', flat=True).distinct())
        rows = []
        for c in qs.order_by('-film__film_date', 'start_s'):
            clip = self._clip_row(c)
            clip.update(film_title=c.film.title, film_date=c.film.film_date, graded=c.id in graded)
            rows.append(clip)
        if filters.get('player_id'):
            rows = [c for c in rows if filters['player_id'] in c['player_ids']]
        if filters.get('position'):
            from backend.core import DEMO
            ids = {p['id'] for p in DEMO['players'] if p['position_group'] == filters['position']}
            rows = [c for c in rows if ids & set(c['player_ids'])]
        if filters.get('tag'):
            rows = [c for c in rows if filters['tag'].lower() in c['tags']]
        if filters.get('ungraded'):
            rows = [c for c in rows if not c['graded']]
        if filters.get('search'):
            words = filters['search'].lower()
            rows = [c for c in rows if words in f"{c['label'] or ''} {c['formation'] or ''} {c['result'] or ''} {' '.join(c['tags'])} {c['film_title']}".lower()]
        return rows

    # ---------- playlists ----------
    def playlists(self):
        return [{'id': p.id, 'title': p.title, 'kind': p.kind, 'created_at': p.created_at, 'filter': p.filter,
                 'clip_ids': list(p.entries.order_by('sort').values_list('clip_id', flat=True))} for p in Playlist.objects.order_by('-id')]

    def save_playlist(self, raw, playlist_id=None):
        title = clean(raw.get('title'), 'Title', 120, required=True)
        kind = raw.get('kind', 'cutup')
        if kind not in PLAYLIST_KINDS:
            raise ValueError('Kind is cut-up, teach list or good plays.')
        ids = raw.get('clip_ids') or []
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            raise ValueError('clip_ids must be numbers.')
        ids = list(dict.fromkeys(ids))
        if kind == 'teach' and len(ids) > TEACH_LIMIT:
            raise ValueError(f'A Teach list holds up to {TEACH_LIMIT} clips.')
        if set(ids) - set(Clip.objects.filter(id__in=ids).values_list('id', flat=True)):
            raise ValueError('A clip in this list no longer exists.')
        with transaction.atomic():
            if playlist_id is None:
                playlist_id = Playlist.objects.create(title=title, kind=kind, filter=raw.get('filter'), created_at=now_iso()).id
            else:
                if not Playlist.objects.filter(id=playlist_id).exists():
                    raise KeyError('Playlist not found.')
                Playlist.objects.filter(id=playlist_id).update(title=title, kind=kind, filter=raw.get('filter'))
                PlaylistClip.objects.filter(playlist_id=playlist_id).delete()
            PlaylistClip.objects.bulk_create([PlaylistClip(playlist_id=playlist_id, clip_id=c, sort=n) for n, c in enumerate(ids)])
        return next(p for p in self.playlists() if p['id'] == playlist_id)

    def delete_playlist(self, playlist_id):
        if not Playlist.objects.filter(id=playlist_id).exists():
            raise KeyError('Playlist not found.')
        Playlist.objects.filter(id=playlist_id).delete()

    # ---------- notes at a time ----------
    @staticmethod
    def _note_row(n):
        f = n.film
        return {'id': n.id, 'film_id': n.film_id, 'clip_id': n.clip_id, 't_seconds': n.t_seconds, 'text': n.text, 'tags': n.tags or [],
                'tone': n.tone, 'show_in_pack': n.show_in_pack, 'created_at': n.created_at, 'film_title': f.title, 'film_date': f.film_date,
                'link_kind': f.link_kind, 'film_ref': f.source_ref, 'player_ids': list(n.players.values_list('player_id', flat=True))}

    def _note_fields(self, raw, roster, partial=False):
        out = {}
        if not partial or 't_seconds' in raw:
            t = raw.get('t_seconds')
            if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 6 * 3600:
                raise ValueError('The note needs a time in the film.')
            out['t_seconds'] = round(float(t), 2)
        if not partial or 'text' in raw:
            out['text'] = clean(raw.get('text'), 'Note', 2000, required=True)
        if 'tags' in raw or not partial:
            out['tags'] = clean_tags(raw.get('tags') or [])
        if 'tone' in raw or not partial:
            tone = raw.get('tone') or None
            if tone is not None and tone not in TONES:
                raise ValueError('Tone is Praise, Improve or Observation.')
            out['tone'] = tone
        if 'show_in_pack' in raw or not partial:
            out['show_in_pack'] = bool(raw.get('show_in_pack'))
        if 'clip_id' in raw:
            out['clip_id'] = raw.get('clip_id') if isinstance(raw.get('clip_id'), int) else None
        players = None
        if 'player_ids' in raw or not partial:
            players = raw.get('player_ids') or []
            if not isinstance(players, list) or any(p not in roster for p in players):
                raise ValueError('Choose players from the roster.')
        return out, players

    def film_notes(self, film_id=None, player_id=None):
        qs = FilmNote.objects.select_related('film').order_by('film_id', 't_seconds')
        if film_id is not None:
            qs = qs.filter(film_id=film_id)
        notes = [self._note_row(n) for n in qs]
        if player_id:
            notes = [n for n in notes if player_id in n['player_ids']]
        return notes

    def get_film_note(self, note_id):
        n = FilmNote.objects.select_related('film').filter(id=note_id).first()
        if n is None:
            raise KeyError('Film note not found.')
        return self._note_row(n)

    def create_film_note(self, film_id, raw, roster):
        fields, players = self._note_fields(raw, roster)
        self._film(film_id)
        if fields.get('clip_id') and not Clip.objects.filter(id=fields['clip_id']).exists():
            fields['clip_id'] = None
        created = raw.get('created_at') if isinstance(raw.get('created_at'), str) and _is_iso(raw['created_at']) else now_iso()
        with transaction.atomic():
            n = FilmNote.objects.create(film_id=film_id, created_at=created, **fields)
            FilmNotePlayer.objects.bulk_create([FilmNotePlayer(film_note=n, player_id=p) for p in dict.fromkeys(players)])
        return self.get_film_note(n.id)

    def update_film_note(self, note_id, raw, roster):
        fields, players = self._note_fields(raw, roster, partial=True)
        n = FilmNote.objects.filter(id=note_id).first()
        if n is None:
            raise KeyError('Film note not found.')
        with transaction.atomic():
            for k, v in fields.items():
                setattr(n, k, v)
            n.save()
            if players is not None:
                FilmNotePlayer.objects.filter(film_note_id=note_id).delete()
                FilmNotePlayer.objects.bulk_create([FilmNotePlayer(film_note_id=note_id, player_id=p) for p in dict.fromkeys(players)])
        return self.get_film_note(note_id)

    def delete_film_note(self, note_id):
        if not FilmNote.objects.filter(id=note_id).exists():
            raise KeyError('Film note not found.')
        FilmNote.objects.filter(id=note_id).delete()

    # ---------- quick grade ----------
    def set_grade(self, clip_id, player_id, raw, roster):
        if player_id not in roster:
            raise ValueError('Choose a player from the roster.')
        if raw.get('result') not in GRADE_RESULTS:
            raise ValueError('Grade is ✓ did the job, ✗ missed, or ✗* critical.')
        marks = {}
        for key in ('technique', 'effort'):
            value = raw.get(key)
            if value not in (None, 0, 1, True, False):
                raise ValueError(f'{key.capitalize()} is + or −.')
            marks[key] = None if value is None else int(bool(value))
        reason = clean(raw.get('reason'), 'Reason', 140)
        if not Clip.objects.filter(id=clip_id).exists():
            raise KeyError('Clip not found.')
        grade, created = QuickGrade.objects.get_or_create(clip_id=clip_id, player_id=player_id,
                                                          defaults={'result': raw['result'], 'reason': reason, 'created_at': now_iso(), **marks})
        if not created:
            grade.result, grade.technique, grade.effort, grade.reason = raw['result'], marks['technique'], marks['effort'], reason
            grade.save()
        return self.grades(clip_id=clip_id)

    def bulk_grade(self, clip_id, player_ids, roster, keep_existing=True):
        c = Clip.objects.filter(id=clip_id).first()
        if c is None:
            raise KeyError('Clip not found.')
        existing = set(QuickGrade.objects.filter(clip_id=clip_id).values_list('player_id', flat=True))
        targets = player_ids or c.player_ids or []
        if not targets:
            raise ValueError('Tag players in this clip first.')
        for player_id in targets:
            if keep_existing and player_id in existing:
                continue
            self.set_grade(clip_id, player_id, {'result': 'won'}, roster)
        return self.grades(clip_id=clip_id)

    def delete_grade(self, clip_id, player_id):
        QuickGrade.objects.filter(clip_id=clip_id, player_id=player_id).delete()

    def grades(self, clip_id=None, film_id=None, player_id=None):
        qs = QuickGrade.objects.select_related('clip')
        if clip_id is not None:
            qs = qs.filter(clip_id=clip_id)
        if film_id is not None:
            qs = qs.filter(clip__film_id=film_id)
        if player_id is not None:
            qs = qs.filter(player_id=player_id)
        return [{'id': g.id, 'clip_id': g.clip_id, 'player_id': g.player_id, 'result': g.result, 'technique': g.technique, 'effort': g.effort,
                 'reason': g.reason, 'created_at': g.created_at, 'film_id': g.clip.film_id} for g in qs.order_by('clip_id', 'player_id')]

    def film_summary(self, film_id):
        by_player = {}
        for r in self.grades(film_id=film_id):
            by_player.setdefault(r['player_id'], []).append(r)
        written = {s.player_id: {'film_id': s.film_id, 'player_id': s.player_id, 'coaching_points': s.coaching_points, 'work_on': s.work_on,
                                 'summary': s.summary, 'updated_at': s.updated_at} for s in FilmSummary.objects.filter(film_id=film_id)}
        return {p: {**grade_summary(g), 'written': written.get(p)} for p, g in by_player.items()} | \
               {p: {**grade_summary([]), 'written': w} for p, w in written.items() if p not in by_player}

    def player_film_summary(self, player_id):
        rows = self.grades(player_id=player_id)
        films = {}
        for r in rows:
            films.setdefault(r['film_id'], []).append(r)
        return {'overall': grade_summary(rows), 'films': {f: grade_summary(g) for f, g in films.items()}}

    def save_written_summary(self, film_id, player_id, raw, roster):
        if player_id not in roster:
            raise ValueError('Choose a player from the roster.')
        fields = {k: clean(raw.get(k), k.replace('_', ' ').capitalize(), 2000) for k in ('coaching_points', 'work_on', 'summary')}
        self._film(film_id)
        FilmSummary.objects.update_or_create(film_id=film_id, player_id=player_id, defaults={**fields, 'updated_at': now_iso()})
        return fields

    # ---------- diagrams ----------
    @staticmethod
    def _diagram_row(d):
        return {'id': d.id, 'title': d.title, 'template': d.template, 'schema_version': d.schema_version, 'meeting_id': d.meeting_id,
                'note_id': d.note_id, 'film_id': d.film_id, 't_seconds': d.t_seconds, 'remember': d.remember, 'alt_text': d.alt_text,
                'created_at': d.created_at, 'updated_at': d.updated_at, 'objects': d.drawing, 'tags': d.tags or [],
                'player_ids': list(d.players.values_list('player_id', flat=True)), 'has_preview': bool(d.preview_png_path),
                'has_background': bool(d.background_path)}

    def list_diagrams(self, meeting_id=None, film_id=None, note_id=None, player_id=None):
        qs = PlayDiagram.objects.all()
        if meeting_id is not None:
            qs = qs.filter(meeting_id=meeting_id)
        if film_id is not None:
            qs = qs.filter(film_id=film_id)
        if note_id is not None:
            qs = qs.filter(note_id=note_id)
        items = [self._diagram_row(d) for d in qs.order_by('-updated_at', '-id')]
        if player_id:
            items = [d for d in items if player_id in d['player_ids'] or any(o.get('player_id') == player_id for o in d['objects'])]
        return items

    def get_diagram(self, diagram_id):
        d = PlayDiagram.objects.filter(id=diagram_id).first()
        if d is None:
            raise KeyError('Drawing not found.')
        return self._diagram_row(d)

    def _save_png(self, data_url, folder):
        mime, raw = parse_data_url(data_url)
        (self.files / folder).mkdir(parents=True, exist_ok=True)
        name = f"{folder}/{uuid.uuid4().hex}.{'png' if mime == 'image/png' else 'jpg'}"
        (self.files / name).write_bytes(raw)
        return name

    def save_diagram(self, raw, roster, meetings_ids, diagram_id=None):
        if not isinstance(raw, dict):
            raise ValueError('Drawing must be an object.')
        template = raw.get('template', 'play')
        objects = validate_objects(raw.get('objects', []), template)
        fields = {'title': clean(raw.get('title'), 'Name', 120) or 'Untitled play', 'template': template, 'schema_version': 1,
                  'drawing': objects, 'remember': clean(raw.get('remember'), 'What to remember', 2000),
                  'alt_text': clean(raw.get('alt_text'), 'Alt text', 500), 'tags': clean_tags(raw.get('tags') or [])}
        meeting_id = raw.get('meeting_id') or None
        if meeting_id is not None and meeting_id not in meetings_ids:
            raise ValueError('That meeting does not exist.')
        fields['meeting_id'] = meeting_id
        note_id = raw.get('note_id')
        fields['note_id'] = note_id if isinstance(note_id, int) else None
        film_id = raw.get('film_id')
        if film_id is not None:
            self.get_film(film_id)
        fields['film_id'] = film_id
        t = raw.get('t_seconds')
        fields['t_seconds'] = round(float(t), 2) if isinstance(t, (int, float)) and not isinstance(t, bool) and t >= 0 else None
        players = raw.get('player_ids') or []
        if not isinstance(players, list) or any(p not in roster for p in players):
            raise ValueError('Choose players from the roster.')
        if raw.get('preview'):
            fields['preview_png_path'] = self._save_png(raw['preview'], 'previews')
        if raw.get('background') and template == 'frame':
            fields['background_path'] = self._save_png(raw['background'], 'frames')
        stamp = now_iso()
        with transaction.atomic():
            if diagram_id is None:
                diagram_id = PlayDiagram.objects.create(created_at=stamp, updated_at=stamp, **fields).id
            else:
                current = PlayDiagram.objects.select_for_update().filter(id=diagram_id).first()
                if current is None:
                    raise KeyError('Drawing not found.')
                if raw.get('base_updated_at') and raw['base_updated_at'] != current.updated_at:
                    raise ConflictError('This drawing was changed in another tab. Reload it before saving.')
                PlayDiagram.objects.filter(id=diagram_id).update(**fields, updated_at=stamp)
            DiagramPlayer.objects.filter(diagram_id=diagram_id).delete()
            DiagramPlayer.objects.bulk_create([DiagramPlayer(diagram_id=diagram_id, player_id=p) for p in dict.fromkeys(players)])
        return self.get_diagram(diagram_id)

    def diagram_file(self, diagram_id, kind):
        d = PlayDiagram.objects.filter(id=diagram_id).first()
        name = d and (d.preview_png_path if kind == 'preview' else d.background_path)
        if not name:
            raise KeyError('Image not found.')
        path = (self.files / name).resolve()
        if self.files.resolve() not in path.parents or not path.is_file():
            raise KeyError('Image not found.')
        return path

    def delete_diagram(self, diagram_id):
        self.get_diagram(diagram_id)
        PlayDiagram.objects.filter(id=diagram_id).delete()

    # ---------- skill checks ----------
    def position_skills(self, position):
        seed_position_skills()
        return list(PositionSkill.objects.filter(position=position).order_by('sort').values_list('skill', flat=True))

    def set_position_skills(self, position, skills):
        if position not in DEFAULT_SKILLS:
            raise ValueError('Unknown position room.')
        names = [clean(s, 'Skill', 60, required=True) for s in skills] if isinstance(skills, list) else None
        if not names or len(names) > 8:
            raise ValueError('List 1 to 8 skills.')
        seed_position_skills()
        with transaction.atomic():
            PositionSkill.objects.filter(position=position).delete()
            for n, s in enumerate(dict.fromkeys(names)):
                PositionSkill.objects.create(position=position, skill=s, sort=n)
        return self.position_skills(position)

    def add_skill_check(self, player_id, raw, roster):
        if player_id not in roster:
            raise KeyError('Player not found.')
        skill = clean(raw.get('skill'), 'Skill', 60, required=True)
        score = raw.get('score')
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
            raise ValueError('Score is 1 to 5.')
        why = clean(raw.get('why'), 'Why', 500, required=True)
        kind = raw.get('source_kind') or 'practice'
        if kind not in ('film', 'meeting', 'practice', 'game'):
            raise ValueError('From is film, meeting, practice or game.')
        day = raw.get('check_date') or date.today().isoformat()
        date.fromisoformat(day)
        SkillCheck.objects.create(player_id=player_id, skill=skill, score=score, why=why, source_kind=kind,
                                  source_ref=clean(raw.get('source_ref'), 'From', 120), check_date=day, created_at=now_iso())
        return self.skill_checks(player_id)

    def skill_checks(self, player_id):
        rows = [{'id': c.id, 'player_id': c.player_id, 'skill': c.skill, 'score': c.score, 'why': c.why, 'source_kind': c.source_kind,
                 'source_ref': c.source_ref, 'check_date': c.check_date, 'created_at': c.created_at}
                for c in SkillCheck.objects.filter(player_id=player_id).order_by('check_date', 'id')]
        skills = {}
        for r in rows:
            skills.setdefault(r['skill'], []).append(r)
        return {'checks': rows, 'skills': {s: {'latest': c[-1], 'history': [{'date': x['check_date'], 'score': x['score']} for x in c],
                                               **skill_trend([x['score'] for x in c])} for s, c in skills.items()}, 'scale': SCALE}

    def delete_skill_check(self, check_id):
        if not SkillCheck.objects.filter(id=check_id).delete()[0]:
            raise KeyError('Skill check not found.')

    # ---------- film packs ----------
    def create_pack(self, raw, roster, rooms):
        if not isinstance(raw, dict):
            raise ValueError('Pack must be an object.')
        title = clean(raw.get('title'), 'Title', 120, required=True)
        kind, ref = raw.get('audience_kind'), raw.get('audience_ref')
        if kind == 'player' and ref not in roster or kind == 'room' and ref not in rooms or kind not in ('player', 'room'):
            raise ValueError('Choose one player or one position room.')
        clip_ids = [i for i in raw.get('clip_ids') or [] if isinstance(i, int)][:15]
        good_ids = [i for i in raw.get('good_clip_ids') or [] if isinstance(i, int)][:8]
        note_ids = [i for i in raw.get('note_ids') or [] if isinstance(i, int)][:20]
        diagram_ids = [i for i in raw.get('diagram_ids') or [] if isinstance(i, int)][:3]
        questions = [clean(q, 'Question', 300) for q in raw.get('questions') or [] if isinstance(q, str) and q.strip()][:3]
        homework = [clean(h, 'Homework', 300) for h in raw.get('homework') or [] if isinstance(h, str) and h.strip()][:5]
        notes = [self.get_film_note(n) for n in note_ids]
        if [n for n in notes if not n['show_in_pack'] or SENSITIVE_WORDS.search(n['text'] + ' ' + ' '.join(n['tags']))]:
            raise ValueError('Some notes are private (health, insurance or not marked "Show in film pack") and cannot go in a pack.')
        for d in diagram_ids:
            self.get_diagram(d)
        if set(clip_ids + good_ids) - set(Clip.objects.values_list('id', flat=True)):
            raise ValueError('A clip in this pack no longer exists.')
        due = raw.get('due_date') or None
        if due:
            date.fromisoformat(due)
        items = {'clip_ids': clip_ids, 'good_clip_ids': good_ids, 'note_ids': note_ids, 'diagram_ids': diagram_ids, 'questions': questions, 'homework': homework}
        expires = (datetime.now() + timedelta(days=14)).replace(microsecond=0).isoformat()
        pack = FilmPack.objects.create(token=secrets.token_urlsafe(24), title=title, audience_kind=kind, audience_ref=ref, items=items,
                                       include_scores=bool(raw.get('include_scores')), due_date=due, expires_at=expires, created_at=now_iso())
        return self.get_pack(pack.id)

    @staticmethod
    def _pack(p):
        row = {'id': p.id, 'token': p.token, 'title': p.title, 'audience_kind': p.audience_kind, 'audience_ref': p.audience_ref,
               'include_scores': int(p.include_scores), 'due_date': p.due_date, 'expires_at': p.expires_at, 'revoked_at': p.revoked_at,
               'created_at': p.created_at, 'first_opened_at': p.first_opened_at, 'last_opened_at': p.last_opened_at, 'watched_at': p.watched_at,
               'items': p.items}
        row['state'] = 'revoked' if p.revoked_at else 'expired' if p.expires_at < now_iso() else 'ready'
        return row

    def list_packs(self):
        return [self._pack(p) for p in FilmPack.objects.order_by('-id')]

    def get_pack(self, pack_id):
        p = FilmPack.objects.filter(id=pack_id).first()
        if p is None:
            raise KeyError('Film pack not found.')
        return self._pack(p)

    def revoke_pack(self, pack_id):
        if not FilmPack.objects.filter(id=pack_id, revoked_at__isnull=True).update(revoked_at=now_iso()):
            raise KeyError('Film pack not found or already closed.')
        return self.get_pack(pack_id)

    def open_pack(self, token, players):
        """Player view through the shared link. Expired or revoked → KeyError (404). Records opened time."""
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,64}', token):
            raise KeyError('Film pack not found.')
        p = FilmPack.objects.filter(token=token).first()
        if p is None or p.revoked_at or p.expires_at < now_iso():
            raise KeyError('This film pack was closed or has expired. Ask your coach for a new link.')
        stamp = now_iso()
        p.first_opened_at = p.first_opened_at or stamp
        p.last_opened_at = stamp
        p.save(update_fields=['first_opened_at', 'last_opened_at'])
        pack = self._pack(p)
        items = pack['items']
        names = {pl['id']: pl for pl in players}
        all_clips = {c['id']: c for c in self.clips()}
        films = {}

        def film_info(film_id):
            if film_id not in films:
                f = self.get_film(film_id)
                films[film_id] = {'id': f['id'], 'title': f['title'], 'film_date': f['film_date'], 'source_type': f['source_type'], 'link_kind': f['link_kind'],
                                  'embed_id': f['embed_id'], 'link': f['source_ref'] if f['source_type'] == 'link' else None, 'playable': f['playable']}
            return films[film_id]

        def clip_view(c):
            return {k: c[k] for k in ('id', 'film_id', 'start_s', 'end_s', 'label', 'down', 'distance', 'play_type', 'formation')} | {'film': film_info(c['film_id'])}
        notes = [self.get_film_note(n) for n in items['note_ids']]
        safe_notes = [{'t_seconds': n['t_seconds'], 'text': n['text'], 'film': film_info(n['film_id']), 'clip_id': n['clip_id'], 'tone': n['tone']}
                      for n in notes if n['show_in_pack'] and not SENSITIVE_WORDS.search(n['text'] + ' ' + ' '.join(n['tags']))]
        diagrams = []
        for d in items['diagram_ids']:
            try:
                g = self.get_diagram(d)
                diagrams.append({'id': g['id'], 'title': g['title'], 'remember': g['remember'], 'alt_text': g['alt_text'], 'has_preview': g['has_preview']})
            except KeyError:
                continue
        audience = names[pack['audience_ref']]['name'] if pack['audience_kind'] == 'player' and pack['audience_ref'] in names else f"{pack['audience_ref']} room"
        view = {'title': pack['title'], 'audience': audience, 'due_date': pack['due_date'], 'expires_at': pack['expires_at'], 'watched_at': pack['watched_at'],
                'clips': [clip_view(all_clips[c]) for c in items['clip_ids'] if c in all_clips],
                'good_plays': [clip_view(all_clips[c]) for c in items['good_clip_ids'] if c in all_clips],
                'notes': safe_notes, 'diagrams': diagrams, 'questions': items['questions'], 'homework': items['homework']}
        if pack['include_scores'] and pack['audience_kind'] == 'player':
            view['film_grade'] = self.player_film_summary(pack['audience_ref'])['overall']
        return view

    def pack_watched(self, token):
        p = FilmPack.objects.filter(token=token).first()
        if p is None or p.revoked_at or p.expires_at < now_iso():
            raise KeyError('This film pack was closed or has expired.')
        p.watched_at = now_iso()
        p.save(update_fields=['watched_at'])

    def pack_diagram_ok(self, token, diagram_id):
        p = FilmPack.objects.filter(token=token).first()
        return bool(p) and not p.revoked_at and p.expires_at >= now_iso() and diagram_id in p.items['diagram_ids']


METHODS = [n for n in dir(FilmRoom) if not n.startswith('__')]


def take_over(old_room, files_dir):
    """Areas not moved yet call the old film-room object: point every method at the Django models."""
    room = FilmRoom(files_dir)
    for name in METHODS:
        setattr(old_room, name, getattr(room, name))
    old_room.files = room.files
    return room
