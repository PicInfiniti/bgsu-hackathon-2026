"""Film helpers that are code only (no AI): times, the demo recap, bell items and Ask Aivana answers on the film pages.
Ported from backend/film_routes.py."""
import re
from datetime import timedelta

from backend import aivana_notes
from backend import coach_logic as logic
from backend.core import DEMO
from backend.film import next_game, repeat_corrections
from backend.notebook import expand_events


def mmss(seconds):
    seconds = int(seconds)
    return f'{seconds // 60:02d}:{seconds % 60:02d}'


def demo_film_recap(notes):
    """Code-only recap for Demo: groups the coach's written notes by player."""
    names = {p['id']: p['name'] for p in DEMO['players']}
    per_player = {}
    for n in notes:
        for pid in n['player_ids'] or ['team']:
            per_player.setdefault(pid, {'player': names.get(pid, 'Whole team'), 'player_id': None if pid == 'team' else pid, 'points': [], 'homework': []})
            per_player[pid]['points'].append(f"{mmss(n['t_seconds'])} {n['text']}")
    improve = [n for n in notes if n['tone'] == 'improve']
    return {'summary': f"{len(notes)} notes on this film, {len(improve)} marked Improve.", 'per_player': list(per_player.values()),
            'this_week_work_on': improve[0]['text'] if improve else (notes[0]['text'] if notes else '')}


def film_notifications(film, now):
    """Bell items from film packs (opened / watched) and repeat corrections. Code only."""
    names = {p['id']: p['name'] for p in DEMO['players']}
    out = []
    for pack in film.list_packs():
        who = names.get(pack['audience_ref'], f"{pack['audience_ref']} room")
        if pack['first_opened_at']:
            out.append({'key': f"pack_opened:{pack['id']}", 'kind': 'pack', 'text': f"Film pack opened: {who}, {pack['title']}", 'link': 'film', 'created_at': pack['first_opened_at']})
        if pack['watched_at']:
            out.append({'key': f"pack_watched:{pack['id']}", 'kind': 'pack', 'text': f"Film pack watched: {who}, {pack['title']}", 'link': 'film', 'created_at': pack['watched_at']})
        if pack['state'] == 'ready' and pack['due_date'] and pack['due_date'] < now.date().isoformat() and not pack['first_opened_at']:
            out.append({'key': f"pack_late:{pack['id']}", 'kind': 'pack', 'text': f"Film pack not opened: {who}, was due {pack['due_date']}", 'link': 'film', 'created_at': f"{pack['due_date']}T23:59:00"})
    for flag in repeat_corrections(film.film_notes(), DEMO['players']):
        out.append({'key': f"repeat:{flag['player_id']}:{flag['tag']}:{flag['weeks']}", 'kind': 'repeat', 'text': flag['text'], 'link': f"player:{flag['player_id']}",
                    'created_at': now.replace(microsecond=0).isoformat()})
    return out


def film_answer(film, store, notebook, intent, message, page, selected, mode, reply, cite, now):
    """Ask Aivana on the Film room and player pages. Numbers come from code; changes need a confirm."""
    players = DEMO['players']
    names = {p['id']: p for p in players}
    roster = {p['id'] for p in players}
    rooms = {p['position_group'] for p in players}
    if intent == 'film_cutup':
        room = next((r for r in rooms if re.search(r'\b' + r + r's?\b', message)), None)
        down = re.search(r'\b([1-4])(?:st|nd|rd|th)\s*downs?\b', message, re.I)
        filters = {k: v for k, v in (('position', room), ('down', down.group(1) if down else None)) if v}
        clips = film.clips(filters=filters)
        if not clips:
            return {**reply, 'reply': "I couldn't find clips like that. Tag clips with players and down first."}
        title = ' '.join(x for x in (room, f"{down.group(1)}{['', 'st', 'nd', 'rd', 'th'][int(down.group(1))]} downs" if down else None) if x) or 'Cut-up'
        return {**reply, 'reply': f"{len(clips)} clip{'s' if len(clips) != 1 else ''} match. Save them as the cut-up \"{title}\"?",
                'confirm': {'kind': 'save_playlist', 'label': 'Save cut-up', 'playlist': {'title': title, 'kind': 'cutup', 'clip_ids': [c['id'] for c in clips][:60], 'filter': filters}},
                'citations': cite([{'title': f"{c['film_title']} · {c['label'] or 'clip'}", 'date': c['film_date'], 'link': f"film:{c['film_id']}@{c['start_s']}"} for c in clips[:8]])}
    if intent == 'film_unassigned':
        linked = {i.get('film_note_id') for m in store.list() for i in m['items'] if i.get('film_note_id')}
        notes = [n for n in film.film_notes(selected if page == 'film' and isinstance(selected, int) else None) if n['player_ids'] and n['id'] not in linked]
        if not notes:
            return {**reply, 'reply': 'Every film note with a player already has homework.'}
        return {**reply, 'reply': f"{len(notes)} film note{'s have' if len(notes) != 1 else ' has'} no homework yet. Open one and press Make homework.",
                'citations': cite([{'title': f"{n['film_title']} {int(n['t_seconds']) // 60:02d}:{int(n['t_seconds']) % 60:02d}", 'date': n['created_at'][:10],
                                    'link': f"film:{n['film_id']}@{n['t_seconds']}", 'text': n['text']} for n in notes[:8]])}
    if intent == 'before_game':
        named = logic.players_in_text(message, players)
        pid = named[0]['id'] if named else (selected if page == 'player' and selected in roster else None)
        occ = expand_events(notebook.list_events(), now.date().isoformat(), (now.date() + timedelta(days=120)).isoformat())
        game = next_game(occ, now, logic.homework(store.list(), players), film.list_films(), pid)
        if not game:
            return {**reply, 'reply': 'No game on the schedule yet.'}
        who = names[pid]['name'] if pid else 'The team'
        items = [f"{h['text']} (due {h['due_date']})" for h in game['homework_due'][:5]]
        if game['next_one_on_one']:
            items.append(f"1-on-1: {game['next_one_on_one']['title']} on {game['next_one_on_one']['date']}")
        text = f"{who} before {game['opponent'] or 'the game'} ({game['when'].lower()}): " + ('; '.join(items) if items else 'nothing due.')
        return {**reply, 'reply': text, 'citations': cite([{'title': game['event']['title'], 'date': game['event']['date'], 'link': f"schedule:{game['event']['date']}"}])}
    if not isinstance(selected, int):  # Recap this film (page film): notes only.
        return {**reply, 'reply': 'Open a film first, then ask me to recap it.'}
    notes = film.film_notes(selected)
    if not notes:
        return {**reply, 'reply': 'Add notes at a time first. The recap reads your notes, not the video.'}
    if mode == 'demo':
        result, origin = demo_film_recap(notes), 'demo'
    else:
        result = aivana_notes.film_recap(film.get_film(selected)['title'], [{'time': mmss(n['t_seconds']), 'text': n['text'], 'players': n['player_ids'], 'tags': n['tags'], 'tone': n['tone']} for n in notes], players)
        origin = 'aivana'
    lines = [result['summary']] + [f"• {p['player']}: " + '; '.join(p['points'][:3]) for p in result['per_player'][:6]] + [f"This week work on: {result['this_week_work_on']}"]
    return {**reply, 'origin': origin, 'reply': 'From your notes, not from the video. ' + '\n'.join(lines),
            'citations': cite([{'title': f"{mmss(n['t_seconds'])} {n['text'][:60]}", 'date': n['created_at'][:10], 'link': f"film:{n['film_id']}@{n['t_seconds']}"} for n in notes[:8]])}
