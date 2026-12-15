"""When AI can't be used: friendly answers, the coach's budget stop, and the small "AI off" status for the header.

Kinds: out_of_tokens (Aivana credits empty or the coach's own budget used up), busy (rate limit, Retry-After),
key (key missing, invalid or not allowed) and unavailable (timeout, network, Aivana down). Notes are never lost:
every AI feature saves or keeps the coach's text before it calls Aivana, and the rest of the app keeps working.
"""
import time

from rest_framework.decorators import api_view
from rest_framework.response import Response

from backend import aivana

FRIENDLY = {
    'out_of_tokens': 'Aivana is out of tokens for now. Your notes are safe. You can keep working without AI.',
    'busy': 'Aivana is busy right now. Your notes are safe. Try again in a moment.',
    'key': "AI can't connect: the Aivana key needs attention. Your notes are safe. You can keep working without AI.",
    'unavailable': "Aivana isn't answering right now. Your notes are safe. You can keep working without AI.",
}
PLAYER_TEXT = "AI help isn't available right now. Your notes are safe."
BUDGET_USED = "Aivana is out of tokens for now: this month's AI budget in Settings is used up. Your notes are safe. You can keep working without AI."
NOTICE_AT = (80, 95, 100)
STATE_TTL = 15 * 60  # an AI-off state older than this is forgotten (the next call finds out again)


def friendly(error):
    if getattr(error, 'reason', None) == 'budget':
        return BUDGET_USED
    if getattr(error, 'reason', None) in ('hard_limit', 'demo'):
        return str(error)
    text = FRIENDLY.get(getattr(error, 'kind', None))
    if text and error.kind == 'busy' and error.retry_after:
        text = f'Aivana is busy right now. Your notes are safe. Try again in {error.retry_after} seconds.'
    return text or str(error)


def error_body(error):
    kind = getattr(error, 'kind', None)
    body = {'detail': friendly(error)}
    if kind in aivana.OFF_KINDS:
        body.update(ai_off=kind, retry_after=error.retry_after, technical=str(error) if kind != 'out_of_tokens' else None,
                    reason=getattr(error, 'reason', None))
    return body


def error_response(error):
    response = Response(error_body(error), status=error.status)
    if getattr(error, 'retry_after', None):
        response['Retry-After'] = str(error.retry_after)
    return response


def budget():
    from notes import service as notes_service
    from .usage import allowance
    return allowance(notes_service.settings()['ai_budget'])


def budget_guard():
    """Runs before every Aivana call: at 100% of the coach's allowance nothing is sent."""
    try:
        left = budget()
    except Exception:  # noqa: BLE001 - the guard never blocks AI because of its own trouble
        return
    if left['limit'] and left['used'] >= left['limit']:
        error = aivana.AivanaError(BUDGET_USED, 402, kind='out_of_tokens')
        error.reason = 'budget'
        aivana._mark('out_of_tokens')
        raise error


HARD_STOP = "AI help is paused: this server's free AI allowance is used up. Your notes are safe. You can keep working without AI."
DEMO_STOP = "The online demo makes no AI calls, so it costs nothing to run. Demo mode shows prepared results instead."


def _stop(text, reason):
    error = aivana.AivanaError(text, 402, kind='out_of_tokens')
    error.reason = reason
    aivana._mark('out_of_tokens')
    raise error


def hard_guard():
    """Runs before every Aivana call, before the coach's own budget. Limits come only from the server's
    environment, so they cannot be raised from the app. Unlike the coach's budget, this guard fails closed:
    if usage cannot be counted while a limit is set, nothing is sent."""
    from django.conf import settings
    hard, daily = settings.AI_HARD_LIMIT_TOKENS, settings.AI_DAILY_LIMIT_TOKENS
    if settings.DEMO_MODE and not (settings.DEMO_AI_ALLOWED and hard is not None and daily is not None):
        _stop(DEMO_STOP, 'demo')
    if hard is None and daily is None:
        return
    try:
        from datetime import datetime, timezone as tz
        from django.db.models import F, Sum
        from .models import AiUsage
        tokens = lambda qs: qs.aggregate(t=Sum(F('input_tokens') + F('output_tokens')))['t'] or 0
        today = datetime.now(tz.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        over = (hard is not None and tokens(AiUsage.objects.all()) >= hard) or \
               (daily is not None and tokens(AiUsage.objects.filter(created_at__gte=today)) >= daily)
    except Exception:  # noqa: BLE001 - cannot count, so do not spend
        over = True
    if over:
        _stop(HARD_STOP, 'hard_limit')


def notice_level(percent):
    if percent is None:
        return None
    return max((n for n in NOTICE_AT if percent >= n), default=None)


def current(user):
    """The header's AI status. Players get only on/off; the coach also gets the budget level."""
    from backend.security import private_mode
    from .adapters import sync_private_mode
    state = dict(aivana.ai_state)
    if state['at'] and time.time() - state['at'] > STATE_TTL:
        state = {'kind': None, 'at': None, 'retry_after': None}
    wait = None
    if state['kind'] == 'busy' and state['retry_after']:
        wait = max(0, int(state['at'] + state['retry_after'] - time.time()))
        if not wait:
            state['kind'] = None
    out = {'ai_off': state['kind'], 'retry_after': wait, 'private_mode': sync_private_mode() or private_mode()}
    if getattr(user, 'role', None) == 'coach':
        try:
            left = budget()
        except Exception:  # noqa: BLE001
            left = {'limit': None, 'percent_used': None, 'used': 0, 'remaining': None}
        out.update(percent_used=left['percent_used'], limit=left['limit'], remaining=left['remaining'], notice=notice_level(left['percent_used']))
        if out['notice'] == 100:
            out['ai_off'], out['reason'] = 'out_of_tokens', 'budget'
    out['message'] = (None if not out['ai_off'] else PLAYER_TEXT if getattr(user, 'role', None) != 'coach'
                      else BUDGET_USED if out.get('reason') == 'budget' else FRIENDLY.get(out['ai_off']))
    return out


@api_view(['GET', 'POST'])
def status_view(request):
    """GET: is AI on? POST (Retry): forget the last AI problem, so the next AI action tries Aivana again."""
    if request.method == 'POST':
        aivana._mark(None)
    return Response(current(request.user))
