"""Notebook rules on Django models, ported from backend/notebook.py (notes, versions, pen, photos, folders,
settings, notifications). Same methods and JSON, so other areas can keep calling notebook.<method>."""
import json
import re
import uuid
from datetime import date
from pathlib import Path

from django.conf import settings as django_settings
from django.db import transaction
from django.db.models import Count

from backend.notebook import (CALENDAR_VIEWS, DEFAULT_SETTINGS, INPUT_METHODS, MAX_ATTACHMENTS, MAX_VERSIONS, NOTEBOOKS, NOTIFICATION_KINDS,
                              ROLES, TOURS, TOUR_STATES, VERSION_SOURCES, clean_text, now_iso, parse_data_url, validate_segments)

from .models import Folder, InkStroke, Note, NoteAttachment, NoteVersion, Notification, Setting


def files_dir():
    return Path(django_settings.NOTE_FILES_DIR)


# ---------- settings ----------
def settings():
    stored = {s.key: s.value for s in Setting.objects.all()}
    result = json.loads(json.dumps(DEFAULT_SETTINGS))
    result['profile'] = {'name': None, 'photo': None, 'role': None, **stored.get('profile', {})}
    for key in ('team', 'calendar', 'privacy', 'tours'):
        result[key] = {**result[key], **stored.get(key, {})}
    result['season'] = stored.get('season', {'start': '08-01', 'end': '01-31'})
    for key in ('game_day', 'day_labels'):
        if key in stored:
            result[key] = stored[key]
    result['notification_kinds'].update(stored.get('notification_kinds', {}))
    result['ai_budget'] = {**AI_BUDGET_DEFAULT, **stored.get('ai_budget', {})}
    return result


AI_BUDGET_DEFAULT = {'mode': 'monthly', 'monthly_tokens': None, 'total_tokens': None, 'start_date': None, 'already_used': 0}


def _budget_number(value, low, high, what):
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ValueError(what)
    return value


def validate_ai_budget(budget, current):
    """Monthly budget (resets on the 1st) or a total allowance (for example Aivana's 1M free tokens) counted from a start date."""
    from datetime import date
    from django.utils import timezone
    if not isinstance(budget, dict) or any(k not in AI_BUDGET_DEFAULT for k in budget):
        raise ValueError('Unknown AI budget setting.')
    merged = {**AI_BUDGET_DEFAULT, **current, **budget}
    if merged['mode'] not in ('monthly', 'total'):
        raise ValueError('The AI budget is either monthly or a total allowance.')
    merged['monthly_tokens'] = _budget_number(merged['monthly_tokens'], 1000, 100_000_000,
                                              'The monthly AI budget is a number of tokens from 1,000 to 100,000,000, or empty for no budget.')
    merged['total_tokens'] = _budget_number(merged['total_tokens'], 1000, 1_000_000_000,
                                            'The total allowance is a number of tokens from 1,000 to 1,000,000,000, or empty for none.')
    merged['already_used'] = _budget_number(merged['already_used'] or 0, 0, 1_000_000_000,
                                            'Already used is a number of tokens from 0 to 1,000,000,000.')
    start = merged['start_date']
    if start is not None:
        try:
            if not isinstance(start, str) or date.fromisoformat(start) > timezone.localdate():
                raise ValueError
        except ValueError:
            raise ValueError('The start date is a date (YYYY-MM-DD) that is not in the future.') from None
    if merged['mode'] == 'total' and merged['total_tokens'] and merged['already_used'] > merged['total_tokens']:
        raise ValueError('Already used cannot be more than the total allowance.')
    return merged


def update_settings(raw):
    if not isinstance(raw, dict):
        raise ValueError('Settings must be an object.')
    changes = {}
    if 'profile' in raw:
        profile = raw['profile']
        if not isinstance(profile, dict):
            raise ValueError('Profile must be an object.')
        name = clean_text(profile.get('name') or None, 'Name', 80)
        photo = profile.get('photo') or None
        if photo is not None:
            parse_data_url(photo)
            if len(photo) > 400_000:
                raise ValueError('Use a smaller picture.')
        role = profile.get('role', settings()['profile'].get('role')) or None
        if role is not None and role not in ROLES:
            raise ValueError('Choose a role from the list.')
        changes['profile'] = {'name': (name or '').strip() or None, 'photo': photo, 'role': role}
    if 'team' in raw:
        team = raw['team']
        if not isinstance(team, dict):
            raise ValueError('Team must be an object.')
        changes['team'] = {'name': (clean_text(team.get('name') or None, 'Team name', 80) or '').strip() or None}
    if 'calendar' in raw:
        cal = raw['calendar']
        current = settings()['calendar']
        if not isinstance(cal, dict) or cal.get('default_view', current['default_view']) not in CALENDAR_VIEWS or not isinstance(cal.get('show_homework', current['show_homework']), bool):
            raise ValueError('Calendar view is day, week or month; deadlines are on or off.')
        changes['calendar'] = {**current, **{k: cal[k] for k in ('default_view', 'show_homework') if k in cal}}
    if 'privacy' in raw:
        privacy = raw['privacy']
        current = settings()['privacy']
        if not isinstance(privacy, dict) or any(not isinstance(privacy.get(k, current[k]), bool) for k in ('export_names', 'private_mode')):
            raise ValueError('Privacy choices are on or off.')
        changes['privacy'] = {k: privacy.get(k, current[k]) for k in ('export_names', 'private_mode')}
    if 'tour' in raw:
        tour = raw['tour']
        if not isinstance(tour, dict) or tour.get('id') not in TOURS or tour.get('state') not in (*TOUR_STATES, None):
            raise ValueError('Unknown tour.')
        tours = dict(settings()['tours'])
        if tour['state'] is None:
            tours.pop(tour['id'], None)  # Replay
        else:
            tours[tour['id']] = tour['state']
        changes['tours'] = tours
    if 'season' in raw:
        season = raw['season']
        if not isinstance(season, dict) or not all(re.fullmatch(r'\d{2}-\d{2}', str(season.get(k, ''))) for k in ('start', 'end')):
            raise ValueError('Season dates look like 08-01 and 01-31.')
        for k in ('start', 'end'):
            date.fromisoformat(f"2024-{season[k]}")
        changes['season'] = {'start': season['start'], 'end': season['end']}
    if 'game_day' in raw:
        if raw['game_day'] not in ('saturday', 'friday'):
            raise ValueError('Game day is Saturday or Friday.')
        changes['game_day'] = raw['game_day']
    if 'day_label' in raw:
        entry = raw['day_label']
        if not isinstance(entry, dict):
            raise ValueError('Day label must name a date and a label.')
        day = entry.get('date')
        date.fromisoformat(day)
        labels = settings()['day_labels']
        label = (entry.get('label') or '').strip()
        if len(label) > 40:
            raise ValueError('Keep day labels short.')
        if label:
            labels[day] = label
        else:
            labels.pop(day, None)
        changes['day_labels'] = labels
    if 'notification_kinds' in raw:
        kinds = raw['notification_kinds']
        if not isinstance(kinds, dict) or any(k not in NOTIFICATION_KINDS or not isinstance(v, bool) for k, v in kinds.items()):
            raise ValueError('Unknown notification type.')
        changes['notification_kinds'] = {**settings()['notification_kinds'], **kinds}
    if 'ai_budget' in raw:
        changes['ai_budget'] = validate_ai_budget(raw['ai_budget'], settings()['ai_budget'])
    for key, value in changes.items():
        Setting.objects.update_or_create(key=key, defaults={'value': value})
    return settings()


# ---------- notes ----------
def _note(note_id, full=True):
    n = Note.objects.filter(id=note_id).first()
    if n is None:
        raise KeyError('Note not found.')
    note = {'id': n.id, 'notebook': n.notebook, 'title': n.title, 'body': n.body, 'input_method': n.input_method, 'meeting_id': n.meeting_id,
            'note_date': n.note_date, 'created_at': n.created_at, 'updated_at': n.updated_at, 'player_id': n.player_id, 'folder_id': n.folder_id,
            'summary': n.summary, 'segments': n.segments or []}
    if full:
        note['attachments'] = [{'id': a.id, 'kind': a.kind, 'created_at': a.created_at} for a in n.attachments.order_by('id')]
        note['strokes'] = [{'seq': s.seq, 'color': s.color, 'points': s.points} for s in n.strokes.order_by('seq')]
        note['version_count'] = n.versions.count()
    return note


def list_notes(notebook=None, search=None, folder=None):
    qs = Note.objects.all()
    if notebook:
        if notebook not in NOTEBOOKS:
            raise ValueError('Unknown notebook.')
        qs = qs.filter(notebook=notebook)
    if folder not in (None, '', 'any'):
        if folder == 'none':
            qs = qs.filter(folder__isnull=True)
        else:
            try:
                qs = qs.filter(folder_id=int(folder))
            except (TypeError, ValueError):
                raise ValueError('Unknown folder.') from None
    ids = list(qs.order_by('-updated_at', '-id').values_list('id', flat=True))
    counts = dict(NoteAttachment.objects.values('note_id').annotate(n=Count('id')).values_list('note_id', 'n'))
    notes = [_note(i, full=False) for i in ids]
    for note in notes:
        note['attachment_count'] = counts.get(note['id'], 0)
    if search:
        words = search.casefold()
        notes = [n for n in notes if words in f"{n['title']} {n['body']}".casefold()]
    return notes


def get_note(note_id):
    return _note(note_id)


# ---------- folders ----------
def _folder_id(value):
    if value in (None, '', 'none'):
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError('Unknown folder.')
    f = Folder.objects.filter(id=value).first()
    if f is None:
        raise ValueError('Unknown folder.')
    if f.archived_at:
        raise ValueError('That folder is archived. Restore it first.')
    return value


def folders(include_archived=False):
    counts = dict(Note.objects.filter(folder__isnull=False).values('folder_id').annotate(n=Count('id')).values_list('folder_id', 'n'))
    rows = sorted(Folder.objects.all(), key=lambda f: f.name.lower())
    return [{'id': f.id, 'name': f.name, 'archived_at': f.archived_at, 'created_at': f.created_at, 'note_count': counts.get(f.id, 0)}
            for f in rows if include_archived or not f.archived_at]


def _folder_name(raw, skip_id=None):
    name = (clean_text((raw or {}).get('name') if isinstance(raw, dict) else None, 'Folder name', 40, required=True) or '').strip()
    if any(f['name'].casefold() == name.casefold() and f['id'] != skip_id for f in folders(include_archived=True)):
        raise ValueError('You already have a folder with that name.')
    if name.casefold() in ('all notes', 'private', 'player meetings', 'game plans', 'film observations', 'no folder'):
        raise ValueError('That name is used by a built-in view.')
    return name


def create_folder(raw):
    return get_folder(Folder.objects.create(name=_folder_name(raw), created_at=now_iso()).id)


def get_folder(folder_id):
    folder = next((f for f in folders(include_archived=True) if f['id'] == folder_id), None)
    if not folder:
        raise KeyError('Folder not found.')
    return folder


def update_folder(folder_id, raw):
    get_folder(folder_id)
    if not isinstance(raw, dict):
        raise ValueError('Folder must be an object.')
    if 'name' in raw:
        Folder.objects.filter(id=folder_id).update(name=_folder_name(raw, folder_id))
    if 'archived' in raw:
        if not isinstance(raw['archived'], bool):
            raise ValueError('Archived is true or false.')
        Folder.objects.filter(id=folder_id).update(archived_at=now_iso() if raw['archived'] else None)
    return get_folder(folder_id)


def delete_folder(folder_id):
    """Deleting a folder never deletes notes: they move to No folder."""
    get_folder(folder_id)
    with transaction.atomic():
        moved = Note.objects.filter(folder_id=folder_id).update(folder=None)
        Folder.objects.filter(id=folder_id).delete()
    return {'moved_to_no_folder': moved}


def move_note(note_id, folder_id):
    """Changes only the folder: links, dates, versions and the note itself stay as they are."""
    folder_id = _folder_id(folder_id)
    _note(note_id, full=False)
    Note.objects.filter(id=note_id).update(folder_id=folder_id)
    return _note(note_id)


# ---------- create / edit ----------
def _validate_note(raw, partial=False):
    if not isinstance(raw, dict):
        raise ValueError('Note must be an object.')
    note = {}
    if not partial or 'notebook' in raw:
        if raw.get('notebook') not in NOTEBOOKS:
            raise ValueError("Choose My notes, Player meetings or Game plan.")
        note['notebook'] = raw['notebook']
    if not partial or 'title' in raw:
        note['title'] = (clean_text(raw.get('title') or '', 'Title', 160) or '').strip() or 'Untitled note'
    if not partial or 'body' in raw:
        note['body'] = clean_text(raw.get('body') or '', 'Note', 20000)
    if not partial or 'input_method' in raw:
        method = raw.get('input_method', 'type')
        if method not in INPUT_METHODS:
            raise ValueError('Choose type, pen, photo or voice.')
        note['input_method'] = method
    if not partial or 'note_date' in raw:
        day = raw.get('note_date') or date.today().isoformat()
        date.fromisoformat(day)
        note['note_date'] = day
    if 'meeting_id' in raw:
        meeting_id = raw.get('meeting_id') or None
        if meeting_id is not None and (not isinstance(meeting_id, str) or len(meeting_id) > 100):
            raise ValueError('Invalid meeting link.')
        note['meeting_id'] = meeting_id
    if 'segments' in raw:
        note['segments'] = validate_segments(raw.get('segments'))
    if 'folder_id' in raw:
        note['folder_id'] = _folder_id(raw.get('folder_id'))
    if 'player_id' in raw:
        player_id = raw.get('player_id') or None
        if player_id is not None and (not isinstance(player_id, str) or not re.fullmatch(r'p\d{2}', player_id)):
            raise ValueError('Choose a player from the roster.')
        note['player_id'] = player_id
    return note


def _add_version(note_id, body, source, created_at=None):
    if source not in VERSION_SOURCES:
        raise ValueError('Unknown version source.')
    last = NoteVersion.objects.filter(note_id=note_id).order_by('-id').first()
    if last and last.body == body and source == 'typing':
        return None
    v = NoteVersion.objects.create(note_id=note_id, body=body, created_at=created_at or now_iso(), source=source)
    _prune_versions(note_id)
    return v.id


def _prune_versions(note_id):
    extra = NoteVersion.objects.filter(note_id=note_id).count() - MAX_VERSIONS
    if extra <= 0:
        return
    # Oldest typing versions go first, then other non-save versions. Saves stay.
    for qs in (NoteVersion.objects.filter(note_id=note_id, source='typing'), NoteVersion.objects.filter(note_id=note_id).exclude(source__in=('typing', 'save'))):
        ids = list(qs.order_by('id').values_list('id', flat=True)[:extra])
        NoteVersion.objects.filter(id__in=ids).delete()
        extra -= len(ids)
        if extra <= 0:
            return


def _store_extras(note_id, raw):
    attachments = raw.get('attachments') or []
    if not isinstance(attachments, list):
        raise ValueError('Attachments must be a list.')
    existing = NoteAttachment.objects.filter(note_id=note_id, kind='photo').count()
    if existing + sum(1 for a in attachments if isinstance(a, dict) and a.get('kind') == 'photo') > MAX_ATTACHMENTS:
        raise ValueError('Up to 5 photos per note.')
    for attachment in attachments:
        if not isinstance(attachment, dict) or attachment.get('kind') not in ('ink', 'photo'):
            raise ValueError('Attachments are ink drawings or photos.')
        mime, data = parse_data_url(attachment.get('data_url'))
        folder = files_dir() / str(note_id)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{uuid.uuid4().hex}.{'png' if mime == 'image/png' else 'jpg'}"
        path.write_bytes(data)
        if attachment['kind'] == 'ink':
            for old in NoteAttachment.objects.filter(note_id=note_id, kind='ink'):
                Path(old.path).unlink(missing_ok=True)
            NoteAttachment.objects.filter(note_id=note_id, kind='ink').delete()
        NoteAttachment.objects.create(note_id=note_id, kind=attachment['kind'], path=str(path), created_at=now_iso())
    if 'strokes' in raw:
        strokes = raw['strokes']
        if not isinstance(strokes, list) or len(strokes) > 5000:
            raise ValueError('Too many pen strokes.')
        InkStroke.objects.filter(note_id=note_id).delete()
        for seq, stroke in enumerate(strokes):
            points = stroke.get('points') if isinstance(stroke, dict) else None
            color = stroke.get('color') if isinstance(stroke, dict) else None
            if not isinstance(points, list) or not isinstance(color, str) or len(color) > 20 or len(points) > 5000:
                raise ValueError('Invalid pen stroke.')
            if any(not isinstance(p, list) or len(p) != 4 or not all(isinstance(v, (int, float)) for v in p) for p in points):
                raise ValueError('Pen points are [x, y, time_ms, pressure].')
            InkStroke.objects.create(note_id=note_id, seq=seq, color=color, points=points)
    versions = raw.get('versions') or []
    if not isinstance(versions, list) or len(versions) > MAX_VERSIONS:
        raise ValueError('Too many draft versions.')
    for version in versions:
        if not isinstance(version, dict) or not isinstance(version.get('body'), str):
            raise ValueError('Invalid draft version.')
        _add_version(note_id, version['body'][:20000], version.get('source', 'typing'))


def create_note(raw):
    note = _validate_note(raw)
    stamp = now_iso()
    with transaction.atomic():
        n = Note.objects.create(notebook=note['notebook'], title=note['title'], body=note['body'], input_method=note['input_method'],
                                meeting_id=note.get('meeting_id'), note_date=note['note_date'], created_at=stamp, updated_at=stamp,
                                player_id=note.get('player_id'), segments=note.get('segments'), folder_id=note.get('folder_id'))
        _store_extras(n.id, raw)
        _add_version(n.id, note['body'], 'save')
    return _note(n.id)


def update_note(note_id, raw):
    changes = _validate_note(raw, partial=True)
    with transaction.atomic():
        before = _note(note_id, full=False)
        if changes:
            Note.objects.filter(id=note_id).update(**changes, updated_at=now_iso())  # encrypted fields are sealed by the model fields
        _store_extras(note_id, raw)
        if 'body' in changes and changes['body'] != before['body'] or raw.get('save_version'):
            _add_version(note_id, changes.get('body', before['body']), 'save')
    return _note(note_id)


def delete_note(note_id):
    _note(note_id, full=False)
    for a in NoteAttachment.objects.filter(note_id=note_id):
        Path(a.path).unlink(missing_ok=True)
    Note.objects.filter(id=note_id).delete()  # versions, strokes and attachments go with it


def attachment_path(note_id, attachment_id):
    a = NoteAttachment.objects.filter(id=attachment_id, note_id=note_id).first()
    if a is None or not Path(a.path).is_file():
        raise KeyError('Attachment not found.')
    return Path(a.path)


def versions(note_id):
    _note(note_id, full=False)
    return [{'id': v.id, 'body': v.body, 'created_at': v.created_at, 'source': v.source} for v in NoteVersion.objects.filter(note_id=note_id).order_by('id')]


def add_version(note_id, raw):
    if not isinstance(raw, dict) or not isinstance(raw.get('body'), str) or len(raw['body']) > 20000:
        raise ValueError('A version needs the note text.')
    _note(note_id, full=False)
    return {'id': _add_version(note_id, raw['body'], raw.get('source', 'typing'))}


def restore_version(note_id, version_id):
    v = NoteVersion.objects.filter(id=version_id, note_id=note_id).first()
    if v is None:
        raise KeyError('Version not found.')
    n = Note.objects.get(id=note_id)
    n.body, n.updated_at = v.body, now_iso()
    n.save(update_fields=['body', 'updated_at'])
    _add_version(note_id, v.body, 'restore')
    return _note(note_id)


def set_summary(note_id, summary):
    _note(note_id, full=False)
    n = Note.objects.get(id=note_id)
    n.summary = summary
    n.save(update_fields=['summary'])


# ---------- notifications ----------
def sync_notifications(candidates):
    """Store current candidates by stable key; read state survives refreshes."""
    enabled = settings()['notification_kinds']
    active = [c for c in candidates if enabled.get(c['kind'], True)]
    for item in active:
        obj, created = Notification.objects.get_or_create(key=item['key'], defaults={'kind': item['kind'], 'text': item['text'], 'link': item['link'],
                                                                                     'created_at': item.get('created_at') or now_iso()})
        if not created and (obj.text != item['text'] or obj.link != item['link']):
            obj.text, obj.link = item['text'], item['link']
            obj.save(update_fields=['text', 'link'])
    rows = sorted(Notification.objects.filter(key__in=[c['key'] for c in active]), key=lambda n: (n.created_at, n.id), reverse=True)
    items = [{'id': n.id, 'key': n.key, 'kind': n.kind, 'text': n.text, 'link': n.link, 'created_at': n.created_at, 'read_at': n.read_at} for n in rows]
    return {'items': items, 'unread': sum(1 for i in items if not i['read_at'])}


def mark_notifications_read(ids=None):
    qs = Notification.objects.filter(read_at__isnull=True)
    if ids:
        qs = qs.filter(id__in=ids)
    qs.update(read_at=now_iso())


METHODS = ('settings', 'update_settings', 'list_notes', 'get_note', 'folders', 'create_folder', 'get_folder', 'update_folder', 'delete_folder',
           'move_note', 'create_note', 'update_note', 'delete_note', 'attachment_path', 'versions', 'add_version', 'restore_version',
           'set_summary', 'sync_notifications', 'mark_notifications_read')


def take_over(notebook):
    """Areas not moved yet call these through the old notebook object: point them at the Django models."""
    import sys
    module = sys.modules[__name__]
    for name in METHODS:
        setattr(notebook, name, getattr(module, name))
