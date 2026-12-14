"""Meetings store on Django models, ported from backend/core.py Store (same methods, same rules, same JSON).
Validation, fingerprints and shared-record grouping are the same pure functions as before."""
import uuid
from datetime import datetime, timedelta

from django.db import transaction

from backend.core import DEMO, DuplicateMeeting, repair_text, text, validate_meeting
from backend.grouping import annotate_shared_records

from .models import ExtractionRun, Meeting, RecordEdit

FIELDS = ('player_id', 'player_ids', 'kind', 'text', 'topic', 'skill', 'quote', 'due_date', 'deadline_text', 'confidence', 'scope')


def _row(meeting):
    return {'date': meeting['date'], 'source_note_id': meeting.get('source_note_id'), 'body': meeting}


def all_meetings():
    meetings = [m.body for m in Meeting.objects.all()]
    for meeting in meetings:
        meeting['items'] = annotate_shared_records(meeting['items'], meeting, DEMO['players'])
    return sorted(meetings, key=lambda m: (m['date'], m['id']), reverse=True)


def fingerprint(meeting):
    """Same date, title, attendees and the same records (player, kind, text) = the same meeting."""
    records = sorted((i.get('player_id') or ','.join(sorted(i.get('player_ids') or [])), i['kind'], ' '.join(i['text'].split()).casefold()) for i in meeting['items'])
    return (meeting['date'], ' '.join(repair_text(meeting['title']).split()).casefold(), tuple(sorted(meeting['attendees'])), tuple(records))


def same_content(meeting):
    key = fingerprint(meeting)
    return next((m for m in all_meetings() if fingerprint(m) == key), None)


def meeting_for_note(note_id):
    row = Meeting.objects.filter(source_note_id=note_id).first()
    if row is None:
        return None
    return next((m for m in all_meetings() if m['id'] == row.id), None)


def save(raw):
    meeting = validate_meeting(raw, require_items=True)
    meeting['id'] = str(uuid.uuid4())
    note_id = raw.get('source_note_id')
    if note_id is not None:
        if not isinstance(note_id, int) or isinstance(note_id, bool) or note_id < 1:
            raise ValueError('Invalid source note.')
        existing = meeting_for_note(note_id)
        if existing:
            raise DuplicateMeeting(existing)
        meeting['source_note_id'] = note_id
    meeting['saved_at'] = datetime.now().replace(microsecond=0).isoformat()
    extraction_id = raw.get('extraction_id')
    if extraction_id:
        run = ExtractionRun.objects.filter(id=text(extraction_id, 'extraction id', 100)).first()
        if run and run.saved_meeting_id:
            raise ValueError('This extraction was already approved. Reload the notebook.')
    same = same_content(meeting)
    if same:
        raise DuplicateMeeting(same)  # e.g. the practice-pack sample approved again
    with transaction.atomic():
        baseline = []
        if extraction_id:
            extraction_id = text(extraction_id, 'extraction id', 100)
            run = ExtractionRun.objects.select_for_update().filter(id=extraction_id).first()
            if run is None:
                raise ValueError('Extraction draft not found. Extract again before approval.')
            if run.saved_meeting_id:
                raise ValueError('This extraction was already approved. Reload the notebook.')
            if run.body['meeting'] != validate_meeting(raw):
                raise ValueError('Meeting changed after extraction. Extract again before approval.')
            baseline = run.body['items']
            meeting['origin'] = run.body['origin']
        Meeting.objects.create(id=meeting['id'], **_row(meeting))
        originals = {i['id']: i for i in baseline}
        seen = set()
        for original, saved in zip(raw['items'], meeting['items']):
            draft_id = original.get('id')
            if draft_id is not None:
                draft_id = text(draft_id, 'draft id', 100)
            if draft_id in seen:
                raise ValueError('Duplicate draft record IDs.')
            if draft_id:
                seen.add(draft_id)
            before = originals.get(draft_id)
            changes = {key: {'before': before.get(key) if before else None, 'after': saved.get(key)}
                       for key in FIELDS if (before.get(key) if before else None) != saved.get(key)}
            status = 'added' if before is None else 'edited' if changes else 'unchanged'
            RecordEdit.objects.create(id=str(uuid.uuid4()), meeting_id=meeting['id'], extraction_id=extraction_id or None, draft_id=draft_id,
                                      change_type=status, field_changes=changes)
        for draft_id, before in originals.items():
            if draft_id not in seen:
                changes = {key: {'before': before.get(key), 'after': None} for key in FIELDS if key in before}
                RecordEdit.objects.create(id=str(uuid.uuid4()), meeting_id=meeting['id'], extraction_id=extraction_id, draft_id=draft_id,
                                          change_type='deleted', field_changes=changes)
        if extraction_id:
            ExtractionRun.objects.filter(id=extraction_id).update(saved_meeting_id=meeting['id'])
    meeting['items'] = annotate_shared_records(meeting['items'], meeting, DEMO['players'])
    return meeting


def capture_extraction(meeting, items, warnings, origin, raw_output):
    run_id = str(uuid.uuid4())
    ExtractionRun.objects.create(id=run_id, body=dict(meeting=meeting, items=items, warnings=warnings, origin=origin, raw_output=raw_output,
                                                      created_at=datetime.now().replace(microsecond=0).isoformat()))
    return run_id


def delete_old_drafts(days):
    """Data retention: delete extraction drafts that were never approved (the note copy and the raw AI answer) after `days`.
    Approved meetings and their edit log are kept."""
    if not days:
        return 0
    cutoff = (datetime.now() - timedelta(days=days)).replace(microsecond=0).isoformat()
    old = [run.id for run in ExtractionRun.objects.filter(saved_meeting_id__isnull=True) if (run.body or {}).get('created_at', '') < cutoff]
    ExtractionRun.objects.filter(id__in=old).delete()
    return len(old)


def import_reviewed(records):
    """Preserve approved browser history, IDs and statuses; the database wins conflicts."""
    if not isinstance(records, list) or len(records) > 500:
        raise ValueError('Import up to 500 reviewed meetings at a time.')
    restored = []
    for raw in records:
        meeting = validate_meeting(raw, require_items=True, historical=True)
        if meeting['origin'] != 'demo':
            raise ValueError('Browser migration accepts reviewed demo records only.')
        meeting['id'] = text(raw.get('id'), 'meeting id', 100)
        item_ids = set()
        for item, original in zip(meeting['items'], raw['items']):
            item['id'] = text(original.get('id'), 'item id', 100)
            if item['id'] in item_ids:
                raise ValueError('Item IDs must be unique within a meeting.')
            item_ids.add(item['id'])
            completed = original.get('completed', False)
            if not isinstance(completed, bool) or (item['kind'] != 'action' and completed):
                raise ValueError('Only action records may be completed, using a boolean.')
            item['completed'] = completed
        restored.append(meeting)
    added = 0  # everything was validated first, so bad input can't cause a partial import
    with transaction.atomic():
        for meeting in restored:
            _, created = Meeting.objects.get_or_create(id=meeting['id'], defaults=_row(meeting))
            added += int(created)
    return added


def seed_pack():
    """Install the pre-reviewed practice examples once; never overwrite edits."""
    return import_reviewed(DEMO['meetings'])


def unsaved_runs():
    return [(r.id, r.body) for r in ExtractionRun.objects.filter(saved_meeting_id__isnull=True)]


def complete(meeting_id, item_id, completed):
    if not isinstance(completed, bool):
        raise ValueError('completed must be a boolean.')
    with transaction.atomic():
        row = Meeting.objects.select_for_update().filter(id=meeting_id).first()
        if row is None:
            raise KeyError('Meeting not found.')
        meeting = row.body
        item = next((x for x in meeting['items'] if x['id'] == item_id and x['kind'] == 'action'), None)
        if not item:
            raise KeyError('Action item not found.')
        item['completed'] = completed
        row.body = meeting
        row.save(update_fields=['body'])
    meeting['items'] = annotate_shared_records(meeting['items'], meeting, DEMO['players'])
    return meeting


def repair_seed_text():
    return 0  # seeds are read as UTF-8 here; older cp1252 rows were already repaired before the move
