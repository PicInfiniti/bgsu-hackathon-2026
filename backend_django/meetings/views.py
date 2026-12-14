"""Meetings API on Django: extraction drafts, coach approval, homework completion (same addresses and JSON).
Nothing AI-made is saved until the coach approves it. Coaches only (players use /api/me/homework)."""
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach
from backend import aivana
from backend.core import DEMO, DuplicateMeeting, demo_extract, validate_meeting
from backend.extraction import enrich_demo, normalize_records
from backend.extraction_schema import CATEGORIES
from backend.grouping import annotate_shared_records

from ai.usage import feature

from . import store
from ai.status import error_response, friendly
from backend.attribution import flag_attribution
from backend.health_filter import hold_back
from notes import service as notes_service


def body(request):
    return request.data if isinstance(request.data, dict) else {}


def note_meeting_link(note_id):
    try:
        return notes_service.get_note(note_id).get('meeting_id')
    except KeyError:
        return None


def existing_meeting(note_id):
    """A meeting already approved from this note: by its source note id, or the note's older meeting link."""
    meeting = store.meeting_for_note(note_id)
    if meeting:
        return meeting
    linked = note_meeting_link(note_id)
    return next((m for m in store.all_meetings() if m['id'] == linked), None) if linked else None


@api_view(['GET'])
@permission_classes([IsCoach])
def categories(request):
    return Response({'schema_version': 2, **CATEGORIES})


@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def meetings(request):
    if request.method == 'GET':
        return Response(store.all_meetings())
    data = body(request)
    try:
        if isinstance(data.get('items'), list) and any(not isinstance(item, dict) or item.get('schema_version') != 2 for item in data['items']):
            raise ValueError('Use the current review form to save records with topic and confidence fields.')
        if data.get('origin') == 'aivana' and not data.get('extraction_id'):
            raise ValueError('Aivana records need their extraction draft ID before approval.')
        note_id = data.get('source_note_id')
        if isinstance(note_id, int) and not isinstance(note_id, bool):
            existing = existing_meeting(note_id)
            if existing:
                raise DuplicateMeeting(existing)
        return Response(store.save(data), status=201)
    except DuplicateMeeting as error:
        return Response({'detail': str(error)}, status=409)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)


@api_view(['POST'])
@permission_classes([IsCoach])
def extract(request):
    data = body(request)
    try:
        meeting = validate_meeting(data)
        if data.get('mode') not in ('demo', 'live'):
            raise ValueError('Choose demo or live mode.')
        players = [p for p in DEMO['players'] if p['id'] in meeting['attendees']]
        origin = 'demo' if data['mode'] == 'demo' else 'aivana'
        warnings, raw_outputs = [], []
        if origin == 'demo':
            prepared = demo_extract(meeting)
            items = enrich_demo(prepared, meeting, players)
            raw_outputs.append(prepared)
        else:
            errors = None
            privacy = notes_service.settings()['privacy']
            sent, held_note = meeting, None
            if privacy.get('hold_back_health', True):
                text, held = hold_back(meeting['note'])
                if held:  # health and insurance sentences stay on this computer
                    sent = {**meeting, 'note': text}
                    held_note = (f"{len(held)} sentence{'s' if len(held) != 1 else ''} about health or insurance stayed on this computer and "
                                    "were not sent to Aivana. Add a record by hand if one is needed.")
            for attempt in range(2):
                try:
                    with feature('Extraction', request.user):
                        payload = aivana.extract(sent, players, errors=errors)  # names are pseudonymized inside; Private mode blocks it
                except aivana.AivanaError as error:
                    if not attempt and (error.kind in aivana.OFF_KINDS or error.kind == 'private'):
                        # AI is off (Private mode, out of tokens, busy, key, down): code-only drafts plus adding by hand; the note is kept.
                        from backend.extraction import code_extract
                        items, origin, errors = code_extract(meeting, players), 'code', None
                        warnings = [friendly(error), 'These drafts were found by code, not AI. Check each one, or add homework by hand.' if items else 'No homework was found by code. Add homework by hand.']
                        break
                    if not attempt:
                        raise
                    warnings.append('The corrective extraction failed. Review the first drafts and correct or remove flagged records.')
                    break
                raw_outputs.append(payload)
                try:
                    items, warnings, errors = normalize_records(payload, meeting, players)
                except ValueError as error:
                    raise aivana.AivanaError(str(error)) from None
                if not errors:
                    break
                if attempt:
                    warnings.extend(errors)
            if errors:
                warnings = list(dict.fromkeys(warnings + errors))
                warnings.append('Some records require correction. Unmatched players and invalid source quotes cannot be saved.')
            if held_note and origin == 'aivana':
                warnings.insert(0, held_note)
        items = annotate_shared_records(items, meeting, players)
        flag_attribution(items, meeting['note'], players)  # "Check who this is about": marked for the coach, never removed
        run_id = store.capture_extraction(meeting, items, warnings, origin, raw_outputs)
        store.delete_old_drafts(notes_service.settings()['privacy'].get('keep_drafts_days'))  # retention (off unless the coach sets days)
        return Response({'items': items, 'warnings': warnings, 'origin': origin, 'extraction_id': run_id, 'schema_version': 2})
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    except aivana.AivanaError as error:
        return error_response(error)


@api_view(['GET'])
@permission_classes([IsCoach])
def note_meeting(request, note_id):
    meeting = existing_meeting(note_id)
    if not meeting:
        return Response({'detail': 'No meeting from this note yet.'}, status=404)
    return Response(meeting)


@api_view(['POST'])
@permission_classes([IsCoach])
def import_history(request):
    try:
        return Response({'imported': store.import_reviewed(body(request).get('meetings'))})
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)


@api_view(['PATCH'])
@permission_classes([IsCoach])
def complete(request, meeting_id, item_id):
    try:
        return Response(store.complete(meeting_id, item_id, body(request).get('completed')))
    except KeyError:
        return Response({'detail': 'Action item not found.'}, status=404)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
