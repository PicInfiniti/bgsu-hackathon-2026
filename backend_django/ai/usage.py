"""AI usage: how many Aivana tokens each feature used, and how much of the coach's monthly budget is left.

- Aivana sends real numbers with every answer ("usage": input/output/cached tokens and credits); we store those.
  If an answer had no usage block, we store an estimate (about 4 characters per token) marked as an estimate.
- Aivana has no balance or quota endpoint (the balance is only on its Billing page), so the coach can set a
  monthly token budget in Settings; we show used and remaining against it and warn at 80%.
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
    remaining = percent = None
    if budget:
        remaining = max(0, budget - month['tokens'])
        percent = round(100 * month['tokens'] / budget, 1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    return {'today': totals(AiUsage.objects.filter(created_at__gte=day_start)), 'month': month, 'by_feature': by_feature,
            'budget': budget, 'remaining': remaining, 'percent_used': percent, 'warning': bool(budget) and percent >= WARN_AT,
            'resets_on': next_month.date().isoformat(), 'source': 'Token counts come from Aivana with each answer.',
            'balance_note': "Aivana does not share the account balance with apps; check the Billing page at developers.aivana.ai."}


