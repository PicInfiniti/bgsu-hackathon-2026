"""AI usage: how many Aivana tokens each feature used, and how much of the coach's monthly budget is left.

- Aivana sends real numbers with every answer ("usage": input/output/cached tokens and credits); we store those.
  If an answer had no usage block, we store an estimate (about 4 characters per token) marked as an estimate.
- Aivana has no balance or quota endpoint (the balance is only on its Billing page), so the coach sets either a
  monthly token budget or a total allowance (for example the 1M free tokens) with a start date and the amount
  already used before (copied from the Billing page); we show used and remaining against it and warn at 80%.
- "About N more Ask questions" is an estimate: tokens left divided by the average size of recent Ask calls.
- Private mode sends nothing, so it uses 0 tokens and creates no rows.
- Only numbers are stored: never a prompt, an answer or any player text.
"""
from contextlib import contextmanager
from datetime import timedelta

from django.db.models import Count, Sum
from django.utils import timezone

FEATURES = ('Extraction', 'Ask Aivana', 'Note recap', 'Photo to text', 'Transcript clean-up', 'Prep brief', 'Film recap', 'Player Ask')
WARN_AT = 80


@contextmanager
def feature(name, user=None):
    """Tag the Aivana calls made inside this block with a feature and the coach account."""
    from backend import aivana
    token = aivana.usage_context.set({'feature': name, 'user_id': getattr(user, 'id', None)})
    try:
        yield
    finally:
        aivana.usage_context.reset(token)


def record(info):
    """Listener for backend.aivana: one row per finished Aivana call."""
    from .models import AiUsage
    context = info.get('context') or {}
    AiUsage.objects.create(feature=context.get('feature') or 'Other', user_id=context.get('user_id'), endpoint=info['endpoint'][:40],
                           input_tokens=info['input_tokens'], output_tokens=info['output_tokens'], cached_tokens=info['cached_tokens'],
                           credits=info['credits'], estimated=info['estimated'])


RECENT_CALLS = 20


def average_call(feature_name='Ask Aivana'):
    """Average tokens of the last few calls of a feature (or of any feature if it has none yet); None with no calls."""
    from .models import AiUsage
    for label, qs in ((feature_name, AiUsage.objects.filter(feature=feature_name)), ('any feature', AiUsage.objects.all())):
        recent = list(qs.order_by('-id').values_list('input_tokens', 'output_tokens')[:RECENT_CALLS])
        if recent:
            return round(sum(i + o for i, o in recent) / len(recent)), label, len(recent)
    return None


def allowance(budget, now=None):
    """The budget block: limit, used, left, percent, warning, and how many Ask questions that is about."""
    from .models import AiUsage
    budget = budget if isinstance(budget, dict) else {'mode': 'monthly', 'monthly_tokens': budget}
    now = now or timezone.now()
    local = timezone.localtime(now)
    month_start = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    mode = budget.get('mode') or 'monthly'
    if mode == 'total':
        limit, before = budget.get('total_tokens'), budget.get('already_used') or 0
        qs = AiUsage.objects.all()
        if budget.get('start_date'):
            from datetime import date, datetime, time
            start = timezone.make_aware(datetime.combine(date.fromisoformat(budget['start_date']), time.min))
            qs = qs.filter(created_at__gte=start)
    else:
        limit, before, qs = budget.get('monthly_tokens'), 0, AiUsage.objects.filter(created_at__gte=month_start)
    t = qs.aggregate(i=Sum('input_tokens'), o=Sum('output_tokens'))
    counted = (t['i'] or 0) + (t['o'] or 0)
    used = before + counted
    result = {'mode': mode, 'limit': limit, 'used': used, 'counted_here': counted, 'already_used': before,
              'start_date': budget.get('start_date') if mode == 'total' else None, 'remaining': None, 'percent_used': None,
              'warning': False, 'questions_left': None, 'average_call_tokens': None, 'average_based_on': None}
    if limit:
        result['remaining'] = max(0, limit - used)
        result['percent_used'] = round(100 * used / limit, 1)
        result['warning'] = result['percent_used'] >= WARN_AT
        avg = average_call()
        if avg and avg[0] > 0:
            result['average_call_tokens'], result['average_based_on'] = avg[0], {'feature': avg[1], 'calls': avg[2]}
            result['questions_left'] = result['remaining'] // avg[0]
    return result


def summary(budget=None, now=None):
    from .models import AiUsage
    now = now or timezone.now()
    local = timezone.localtime(now)
    day_start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)

    def totals(qs):
        t = qs.aggregate(calls=Count('id'), input=Sum('input_tokens'), output=Sum('output_tokens'), credits=Sum('credits'))
        tokens = (t['input'] or 0) + (t['output'] or 0)
        return {'calls': t['calls'], 'input_tokens': t['input'] or 0, 'output_tokens': t['output'] or 0, 'tokens': tokens,
                'credits': round(t['credits'] or 0, 6), 'estimated_calls': qs.filter(estimated=True).count()}
    month_qs = AiUsage.objects.filter(created_at__gte=month_start)
    by_feature = []
    for row in month_qs.values('feature').annotate(calls=Count('id'), input=Sum('input_tokens'), output=Sum('output_tokens')).order_by('feature'):
        by_feature.append({'feature': row['feature'], 'calls': row['calls'], 'tokens': (row['input'] or 0) + (row['output'] or 0)})
    month = totals(month_qs)
    left = allowance(budget, now)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    return {'today': totals(AiUsage.objects.filter(created_at__gte=day_start)), 'month': month, 'by_feature': by_feature,
            'allowance': left, 'budget': left['limit'], 'remaining': left['remaining'], 'percent_used': left['percent_used'],
            'warning': left['warning'], 'resets_on': next_month.date().isoformat() if left['mode'] == 'monthly' else None, 'source': 'Token counts come from Aivana with each answer.',
            'balance_note': "Aivana does not share the account balance with apps; check the Billing page at developers.aivana.ai."}


