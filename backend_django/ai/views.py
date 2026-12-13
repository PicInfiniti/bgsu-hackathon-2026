"""AI features on Django: photo-to-text, transcript clean-up, note recap, Ask Aivana, the older player Ask, and the
streamed preparation brief. Same addresses and JSON as before.

Privacy (unchanged rules, enforced here and in backend/aivana.py):
- the Aivana key stays on the server; the browser never calls Aivana;
- Private mode (default ON) means no AI call at all: answers are built by code;
- names, nicknames and jersey numbers are replaced by codes before every AI call and put back afterwards;
- health/private items are never sent; nothing AI-made is saved without the coach's approval; no AI grades."""
import json
import os
import re
from datetime import datetime, timedelta

from django.http import StreamingHttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from accounts.permissions import IsCoach
from backend import security, aivana, aivana_notes
from backend import coach_logic as logic
from backend.assistant import checked_answer, select_context
from backend.assistant_router import Brain
from backend.core import DEMO
from backend.notebook import expand_events, parse_data_url
from backend.preparation import demo_brief, preparation_context

from .adapters import film_room, notebook, store, sync_private_mode
from .usage import feature
from .status import error_response, error_body

NOT_FOUND = "I couldn't find that in your notes."


def body(request):
    return request.data if isinstance(request.data, dict) else {}


def fail(error):
    if isinstance(error, KeyError):
        return Response({'detail': str(error.args[0]) if error.args else 'Not found.'}, status=404)
    if isinstance(error, aivana.AivanaError):
        return error_response(error)
    return Response({'detail': str(error)}, status=422)


def mode_of(data):
    mode = data.get('mode', 'live') if isinstance(data, dict) else 'live'
    if mode not in ('demo', 'live'):
        raise ValueError('Choose demo or live mode.')
    return 'demo' if sync_private_mode() else mode  # Private mode: code-only answers, no AI calls


def occurrences(start, end):
    return expand_events(notebook().list_events(), start, end)


# ---------- note media: photo-to-text and transcript clean-up ----------
@api_view(['POST'])
@permission_classes([IsCoach])
def transcribe(request):
    data = body(request)
    try:
        mode = mode_of(data)
        images = data.get('images')
        if not isinstance(images, list) or not 1 <= len(images) <= 5:
            raise ValueError('Send 1 to 5 images.')
        parsed = []
        for value in images:
            mime, _ = parse_data_url(value)
            parsed.append((mime, value.split(',', 1)[1].strip()))
        if mode == 'demo':
            raise ValueError('Reading handwriting and photos uses Aivana. Switch to Live at the top to try it. Demo makes no AI calls.')
        with feature('Photo to text', request.user):
            return Response(logic.finalize_transcription(aivana_notes.transcribe(parsed, DEMO['players'])))
    except (ValueError, aivana.AivanaError) as error:
        return fail(error)


@api_view(['POST'])
@permission_classes([IsCoach])
def clean_transcript(request):
    data = body(request)
    try:
        mode = mode_of(data)
        text = data.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 20000:
            raise ValueError('Send the spoken words as text (never audio).')
        with feature('Transcript clean-up', request.user):
            # Private mode on: code-only clean-up, no AI call (the words never leave this server).
            by_code = mode == 'demo' or security.private_mode()
            payload = logic.demo_clean_transcript(text, DEMO['players']) if by_code else aivana_notes.clean_transcript(text, DEMO['players'])
        return Response({**logic.finalize_clean(payload, text), 'origin': 'demo' if by_code else 'aivana'})
    except (ValueError, aivana.AivanaError) as error:
        return fail(error)


def recap_for(note_id, mode):
    nb = notebook()
    note = nb.get_note(note_id)
    if not note['body'].strip():
        raise ValueError('Write something in the note first.')
    players = DEMO['players']
    recap = logic.demo_recap(note, players) if mode == 'demo' else logic.finalize_recap(aivana_notes.summarize(note, players), note, players)
    recap.update(origin='demo' if mode == 'demo' else 'aivana', created_at=datetime.now().replace(microsecond=0).isoformat(),
                 note_updated_at=note['updated_at'], events=logic.detect_events(note['body'], note['note_date'], players), notebook=note['notebook'])
    nb.set_summary(note_id, recap)  # a recap is kept with the note; it is the coach's own text, summarized
    return recap


@api_view(['POST'])
@permission_classes([IsCoach])
def summarize(request, note_id):
    try:
        with feature('Note recap', request.user):
            return Response(recap_for(note_id, mode_of(body(request))))
    except (ValueError, KeyError, aivana.AivanaError) as error:
        return fail(error)


# ---------- Ask Aivana ----------
@api_view(['POST'])
@permission_classes([IsCoach])
def assistant_message(request):
    try:
        with feature('Ask Aivana', request.user):
            return Response(answer(body(request)))
    except (ValueError, KeyError, aivana.AivanaError) as error:
        return fail(error)


def answer(data):
    players = DEMO['players']
    message = data.get('message')
    if not isinstance(message, str) or not message.strip() or len(message) > 800:
        raise ValueError('Ask in 1 to 800 characters.')
    message = message.strip()
    mode = mode_of(data)
    page = data.get('page') if data.get('page') in ('home', 'schedule', 'note', 'notebook', 'players', 'homework', 'film', 'player') else 'home'
    selected = data.get('selected_id')
    history = [t for t in data.get('history') or [] if isinstance(t, dict) and t.get('role') in ('user', 'assistant') and isinstance(t.get('text'), str)][-6:]
    now = datetime.now()
    today = now.date()
    st, nb, film = store(), notebook(), film_room()
    brain = Brain(st, nb, film, players)
    intent = logic.detect_intent(message)
    meetings = st.list()
    reply = {'intent': intent, 'citations': [], 'confirm': None, 'buttons': [], 'origin': 'code'}

    def cite(items):
        return [{'source_id': f'S{i + 1}', 'title': x['title'], 'date': x['date'], 'link': x['link'], 'text': x.get('text', '')} for i, x in enumerate(items)]

    ctx_in = data.get('context') if isinstance(data.get('context'), dict) else {}
    if ctx_in.get('player_id') not in {p['id'] for p in players}:
        ctx_in = {**ctx_in, 'player_id': None}
    if page == 'player' and isinstance(selected, str) and not ctx_in.get('player_id'):
        ctx_in = {**ctx_in, 'player_id': selected}
    smart = brain.handle(intent, message, ctx_in, mode, history, today.isoformat(), now, page)
    if smart is not None:
        return {**reply, **smart}
    reply['context'] = brain.context_after(message, ctx_in)

    if intent == 'add_event':
        draft, missing = logic.parse_event_request(message, today, players)
        if not draft:
            return {**reply, 'reply': f"Tell me the {' and '.join(missing)}, like \"Add practice Tuesday 3:30\"."}
        moment = datetime.fromisoformat(draft['start_at'])
        return {**reply, 'reply': f"Add {draft['title']} on {moment.strftime('%a %b')} {moment.day} at {logic.clock(moment)} {moment.strftime('%p')}? Nothing changes until you confirm.",
                'confirm': {'kind': 'add_event', 'label': 'Add to schedule', 'event': draft}}
    if intent == 'mark_done':
        named = logic.players_in_text(message, players)
        rows = [r for r in logic.homework(meetings, players) if not r['completed'] and (not named or r['player_id'] in {p['id'] for p in named})]
        words = set(re.findall(r'[a-z]{4,}', message.casefold())) - {'mark', 'done', 'complete', 'finished', 'homework'}
        ranked = sorted(rows, key=lambda r: -len(words & set(re.findall(r'[a-z]{4,}', r['text'].casefold()))))
        if not named or not ranked:
            return {**reply, 'reply': 'Name the player and the homework, like "Mark Avery\'s film homework done".'}
        top = ranked[0]
        return {**reply, 'reply': f"Mark {top['player_name']}'s homework done: \"{top['text']}\"? Nothing changes until you confirm.",
                'confirm': {'kind': 'mark_done', 'label': 'Mark done', 'meeting_id': top['meeting_id'], 'item_id': top['id']}}
    if intent == 'export':
        return {**reply, 'reply': 'Here is your schedule with homework due dates. It opens in Outlook, Google Calendar and Apple Calendar.',
                'buttons': [{'label': 'Export to phone (.ics)', 'href': '/api/events/export.ics'}]}
    if intent in ('film_cutup', 'film_unassigned', 'before_game') or (intent == 'summarize_note' and page == 'film'):
        from film.logic import film_answer
        return film_answer(film, st, nb, intent, message, page, selected, mode, reply, cite, now)
    if intent in ('summarize_note', 'find_homework', 'fix_spelling'):
        if page != 'note' or not isinstance(selected, int):
            return {**reply, 'reply': 'Open a saved note first, then ask me again.'}
        note = nb.get_note(selected)
        if intent == 'summarize_note':
            recap = recap_for(selected, mode)
            reply['origin'] = recap['origin']
            lines = [recap['summary']] + [f"• {t['player']}: {t['task']}" + (f" (due {t['due_date']})" if t['due_date'] else '') for t in recap['to_dos'][:5]]
            return {**reply, 'reply': 'Recap: ' + '\n'.join(x for x in lines if x), 'recap': recap,
                    'citations': cite([{'title': note['title'], 'date': note['note_date'], 'link': f"note:{note['id']}"}])}
        if intent == 'find_homework':
            return {**reply, 'reply': 'I can send this note to Find homework. You check every item before anything is saved.',
                    'buttons': [{'label': 'Find homework', 'action': 'find_homework', 'note_id': note['id']}]}
        payload = logic.demo_clean_transcript(note['body'], players) if mode == 'demo' else aivana_notes.clean_transcript(note['body'], players)
        cleaned = logic.finalize_clean(payload, note['body'])
        if cleaned['text'] == note['body']:
            return {**reply, 'reply': 'Looks clean already. No changes needed.'}
        return {**reply, 'origin': 'demo' if mode == 'demo' else 'aivana', 'reply': f"I found {len(cleaned['changes'])} fix{'es' if len(cleaned['changes']) != 1 else ''}. Apply them to \"{note['title']}\"?",
                'confirm': {'kind': 'apply_text', 'label': 'Apply fixes', 'note_id': note['id'], 'text': cleaned['text'], 'changes': cleaned['changes']}}
    if intent == 'late':
        late = [r for r in logic.homework(meetings, players) if logic.homework_status(r, today.isoformat()) == 'late']
        if not late:
            return {**reply, 'reply': 'Nobody is late on homework. Nice.'}
        guys = len({r['player_id'] for r in late})
        sources = [{'title': f"{r['player_name']}: {r['text']}", 'date': r['due_date'], 'link': f"player:{r['player_id']}"} for r in late[:8]]
        return {**reply, 'reply': f"{guys} player{'s are' if guys != 1 else ' is'} late on homework ({len(late)} item{'s' if len(late) != 1 else ''}).", 'citations': cite(sources)}
    if intent == 'no_one_on_one':
        since = logic.season_start(today.isoformat())
        missing = [p for p in players if not (logic.last_one_on_one(meetings, p['id']) or '') >= since]
        if not missing:
            return {**reply, 'reply': 'Every player has had a 1-on-1 this season.'}
        sources = [{'title': f"#{p['number']} {p['name']} · {p['position']}", 'date': None, 'link': f"player:{p['id']}"} for p in missing[:12]]
        return {**reply, 'reply': f"{len(missing)} player{'s have' if len(missing) != 1 else ' has'} no 1-on-1 this season" + (', showing the first 12.' if len(missing) > 12 else '.'), 'citations': cite(sources)}
    if intent in ('today', 'list_events'):
        lower = message.casefold()
        start, end, label = today, today + timedelta(days=6 - today.weekday()), 'this week'
        if intent == 'today' or 'today' in lower:
            start, end, label = today, today, 'today'
        elif 'tomorrow' in lower:
            start = end = today + timedelta(days=1)
            label = 'tomorrow'
        elif 'next week' in lower:
            start = today + timedelta(days=7 - today.weekday())
            end, label = start + timedelta(days=6), 'next week'
        items = occurrences(start.isoformat(), end.isoformat())
        target = re.search(r'next (game|practice|1[\s-]?on[\s-]?1|one[\s-]on[\s-]one|meeting|film|lift)', lower)
        if target:
            kind = target.group(1)
            future = [e for e in occurrences(today.isoformat(), (today + timedelta(days=120)).isoformat()) if datetime.fromisoformat(e['start_at']) >= now]
            matches = [e for e in future if (kind in ('game', 'practice', 'film', 'meeting') and e['type'] == kind) or
                       ('1' in kind or 'one' in kind) and (e['audience'] or '').startswith('player:') or kind == 'lift' and 'lift' in e['title'].casefold()]
            if not matches:
                return {**reply, 'reply': NOT_FOUND}
            e = matches[0]
            moment = datetime.fromisoformat(e['start_at'])
            return {**reply, 'reply': f"Next up: {e['title']}, {moment.strftime('%a %b')} {moment.day} at {logic.clock(moment)} {moment.strftime('%p')}.",
                    'citations': cite([{'title': e['title'], 'date': e['date'], 'link': f"schedule:{e['date']}"}])}
        lines = [f"{datetime.fromisoformat(e['start_at']).strftime('%a')} {logic.clock(datetime.fromisoformat(e['start_at']))} {e['title']}" for e in items]
        extra = ''
        if intent == 'today':
            rows = logic.homework(meetings, players)
            due = [r for r in rows if not r['completed'] and r['due_date'] == today.isoformat()]
            late = [r for r in rows if logic.homework_status(r, today.isoformat()) == 'late']
            extra = f" Homework due today: {len(due)}. Late: {len(late)}."
        if not items:
            return {**reply, 'reply': f"Nothing on the schedule {label}.{extra}"}
        return {**reply, 'reply': f"{label.capitalize()}: " + '; '.join(lines[:10]) + '.' + extra,
                'citations': cite([{'title': e['title'], 'date': e['date'], 'link': f"schedule:{e['date']}"} for e in items[:10]])}
    # Open question: answered only from saved notes, events and homework.
    window = (today - timedelta(days=120)).isoformat(), (today + timedelta(days=120)).isoformat()
    film_notes = [{'id': f"f{n['id']}", 'notebook': 'film', 'title': f"Film: {n['film_title']} {int(n['t_seconds']) // 60:02d}:{int(n['t_seconds']) % 60:02d}",
                   'body': n['text'] + ' ' + ' '.join(n['tags']) + ' ' + ' '.join(next((p['name'] for p in players if p['id'] == pid), '') for pid in n['player_ids']),
                   'note_date': n['created_at'][:10], 'link': f"film:{n['film_id']}@{n['t_seconds']}"} for n in film.film_notes()]
    if page == 'player' and isinstance(selected, str) and selected in {p['id'] for p in players} and not logic.players_in_text(message, players):
        message = f"{message} {next(p['name'] for p in players if p['id'] == selected)}"
    sources = logic.search_sources(message, nb.list_notes() + film_notes, occurrences(*window), meetings, players, include_private=mode == 'demo')
    for s in sources:
        if s['kind'] == 'note' and str(s['id']).startswith('f'):
            s['link'] = next(f['link'] for f in film_notes if f['id'] == s['id'])
    if not sources:
        return {**reply, 'reply': NOT_FOUND}
    if mode == 'demo':
        return {**reply, 'origin': 'demo', 'reply': f"Here is what I found in your notes ({len(sources)} match{'es' if len(sources) != 1 else ''}). Demo lists matches; Live writes an answer.",
                'citations': [{k: s[k] for k in ('source_id', 'title', 'date', 'link', 'text')} for s in sources[:6]]}
    result = aivana_notes.answer_question(message, sources, history, today.isoformat())
    known = {s['source_id']: s for s in sources}
    ids = [i for i in dict.fromkeys(result.get('source_ids') or []) if i in known]
    text = str(result.get('answer') or '').strip()
    if not ids or not text:
        return {**reply, 'origin': 'aivana', 'reply': NOT_FOUND}
    return {**reply, 'origin': 'aivana', 'reply': text, 'citations': [{k: known[i][k] for k in ('source_id', 'title', 'date', 'link', 'text')} for i in ids]}


@api_view(['POST'])
@permission_classes([IsCoach])
def player_ask(request):
    """The older player Ask (one player, records with sources)."""
    data = body(request)
    try:
        sync_private_mode()
        question, sources, total, today = select_context(store().list(), data)
        person = next(p for p in DEMO['players'] if p['id'] == data['player_id'])
        result = {'statements': [], 'suggestions': []}
        if sources:
            if data['mode'] == 'demo':
                result['statements'] = [{'text': s['text'], 'source_ids': [s['source_id']]} for s in sources[:8]]
            else:
                try:
                    with feature('Player Ask', request.user):
                        result = checked_answer(aivana.answer_question(question, person, sources, today), sources)
                except ValueError as error:
                    raise aivana.AivanaError(str(error)) from None
        return Response({**result, 'sources': sources, 'matched_count': total, 'context_count': len(sources), 'limited': total > len(sources),
                         'origin': 'demo' if data['mode'] == 'demo' else 'aivana', 'player_id': person['id'], 'question': question})
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    except aivana.AivanaError as error:
        return error_response(error)


# ---------- streamed preparation brief ----------
@api_view(['GET', 'POST'])
@permission_classes([IsCoach])
def prep(request, player_id):
    data = body(request) if request.method == 'POST' else {}
    try:
        context = preparation_context(store().list(), player_id, data)
    except KeyError:
        return Response({'detail': 'Player not found.'}, status=404)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)
    mode = data.get('mode', 'live')
    if mode not in ('demo', 'live'):
        return Response({'detail': 'Choose demo or live preparation.'}, status=422)
    if sync_private_mode():
        mode = 'demo'  # Private mode: the checklist is built by code, nothing goes to Aivana
    if mode == 'live' and not os.environ.get('AIVANA_API_KEY'):
        return Response({'detail': 'Set AIVANA_API_KEY in the backend environment first.'}, status=503)

    user = request.user

    def events():
        metadata = {key: context[key] for key in ('record_count', 'matched_count', 'limited', 'target')}
        metadata['mode'] = mode
        yield f'event: context\ndata: {json.dumps(metadata)}\n\n'
        try:
            if mode == 'demo':
                yield f'event: delta\ndata: {json.dumps({"text": demo_brief(context)})}\n\n'
                yield 'event: done\ndata: {"finish_reason":"stop"}\n\n'
            else:
                with feature('Prep brief', user):
                    for event, payload in aivana.preparation_events(context):
                        yield f'event: {event}\ndata: {json.dumps(payload)}\n\n'
        except (aivana.AivanaError, OSError) as error:
            info = error_body(error) if isinstance(error, aivana.AivanaError) else {'detail': 'The Aivana connection was interrupted. Please retry.', 'ai_off': 'unavailable'}
            yield f'event: error\ndata: {json.dumps({"message": info["detail"], "ai_off": info.get("ai_off"), "retry_after": info.get("retry_after")})}\n\n'
    response = StreamingHttpResponse(events(), content_type='text/event-stream')
    response['Cache-Control'] = 'no-cache'
    return response


# ---------- ICA voice separation ----------
@api_view(['POST'])
@permission_classes([IsCoach])
def voice_separate(request):
    """ICA voice separation of a multi-microphone WAV, on this computer only (never sent to Aivana or stored).
    The coach listens to each track and says who it is: nothing is named automatically."""
    import base64
    import binascii
    from backend import voice_separation
    data = body(request)
    try:
        wav = base64.b64decode(data.get('wav_base64') or '', validate=True)
        speakers = data.get('speakers')
        if not isinstance(speakers, int) or isinstance(speakers, bool):
            raise ValueError('Choose how many people are speaking.')
        return Response(voice_separation.separate_wav(wav, speakers))
    except binascii.Error:
        return Response({'detail': 'Upload a WAV recording.'}, status=422)
    except ValueError as error:
        return Response({'detail': str(error)}, status=422)


# ---------- AI usage (coach only) ----------
@api_view(['GET'])
@permission_classes([IsCoach])
def ai_usage(request):
    from notes import service as notes_service
    from .usage import summary
    s = notes_service.settings()
    return Response({**summary(s['ai_budget']), 'private_mode': s['privacy']['private_mode']})
