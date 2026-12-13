"""Attribution check: does a drafted record really talk about the player it names?

A simple code check after extraction (no AI). A record is flagged "Check who this is about" when:
- the sentence it quotes names other players but not the record's player, or
- the record's player is the one *speaking* ("Jordan said Marcus needs tackling"), and the sentence is about someone else.
Flagged records are only marked for the coach: nothing is removed or changed, and the coach still approves everything.
"""
import re

from .coach_logic import players_in_text, sentences

CHECK = 'Check who this is about'
SPEECH = r"(?:said|says|told (?:me|us|the coach|coach)|mentioned|thinks|thought|feels|felt|asked|reported|claims|claimed|noticed|believes)"


def _sentence_for(quote, note):
    quote_l = (quote or '').strip().casefold()
    if not quote_l:
        return ''
    for s in sentences(note):
        if quote_l[:60] in s.casefold() or s.casefold() in quote_l:
            return s
    return quote or ''


def _mentions(text, player, players):
    return any(p['id'] == player['id'] for p in players_in_text(text, players))


def attribution_issue(item, note, players):
    """A short reason when the record may be about someone else; None when it looks right."""
    player = next((p for p in players if p['id'] == item.get('player_id')), None)
    if not player or item.get('scope') in ('team', 'group') or item.get('player_ids'):
        return None
    sentence = _sentence_for(item.get('quote'), note)
    named = players_in_text(sentence, players)
    others = [p for p in named if p['id'] != player['id']]
    if not named or not others:
        return None  # no names (he/she/they, "everyone") or only this player: nothing to question
    if not _mentions(sentence, player, players):
        return f"{CHECK}: the quote names {', '.join(p['name'] for p in others[:3])}, not {player['name']}."
    # "<speaker> said ... <other>": the record names the speaker, but the words are about the other player.
    for other in others:
        speaker_first = re.search(_name_pattern(player) + r'[^.!?]{0,40}?\b' + SPEECH + r'\b[^.!?]*' + _name_pattern(other), sentence, re.I)
        if speaker_first:
            return f"{CHECK}: {player['name']} is speaking here; the words are about {other['name']}."
    return None


def _name_pattern(p):
    names = sorted({p['name'], *p['name'].split()}, key=len, reverse=True)
    return r'(?:' + '|'.join(re.escape(n) for n in names) + r'|#' + str(p['number']) + r'(?!\d))'


def flag_attribution(items, note, players):
    """Adds the warning and attribution_check=True to records that may be about someone else. Returns how many."""
    flagged = 0
    for item in items:
        reason = attribution_issue(item, note, players)
        if reason:
            item['attribution_check'] = True
            item['warnings'] = [*(item.get('warnings') or []), reason]
            if item.get('confidence') == 'high':
                item['confidence'] = 'medium'
            flagged += 1
    return flagged
