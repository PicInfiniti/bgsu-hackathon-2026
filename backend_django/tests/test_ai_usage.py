"""AI usage: Aivana's own token numbers are stored per call (numbers only), estimates are marked, Private mode counts 0,
the monthly budget shows used/remaining with a warning at 80%, and only coaches can see it."""
import io
import json
from unittest.mock import patch

import pytest
from django.conf import settings
from django.test import Client

from ai.models import AiUsage

pytestmark = pytest.mark.django_db(transaction=True)


def signed_in(who):
    c = Client()
    c.post('/api/auth/login', json.dumps({'email': f'{who}.demo@bgsu.edu', 'password': settings.DEMO_PASSWORD}), content_type='application/json')
    return c


def send(c, method, url, body):
    return getattr(c, method)(url, json.dumps(body), content_type='application/json')


class FakeResponse(io.BytesIO):
    pass


def aivana_answer(usage=True, text='Run the slant again.'):
    body = {'answer': text, 'finish_reason': 'stop', 'structured': None,
            **({'usage': {'input_tokens': 1200, 'output_tokens': 80, 'cached_tokens': 0, 'credits': 0.0021}} if usage else {})}
    return lambda endpoint, payload: FakeResponse(json.dumps(body).encode())


def test_real_numbers_estimates_private_mode_budget_and_coach_only():
    c = signed_in('coach')
    question = {'text': 'number two jordan needs to run the slant', 'mode': 'live'}
    from backend import aivana
    with patch.dict('os.environ', {'AIVANA_API_KEY': 'test-only'}):
        with patch.object(aivana, '_send', side_effect=aivana_answer()) as sent:
            send(c, 'post', '/api/notes/clean-transcript', question)  # Private mode (default ON): nothing is sent
            assert not sent.called and AiUsage.objects.count() == 0
            send(c, 'patch', '/api/settings', {'privacy': {'private_mode': False}})
            send(c, 'post', '/api/notes/clean-transcript', question)
        with patch.object(aivana, '_send', side_effect=aivana_answer(usage=False)):
            send(c, 'post', '/api/notes/clean-transcript', question)
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': True}})
    rows = list(AiUsage.objects.order_by('id'))
    assert [(r.feature, r.input_tokens, r.output_tokens, r.estimated) for r in rows][0] == ('Transcript clean-up', 1200, 80, False)
    assert rows[1].estimated and rows[1].input_tokens > 0 and rows[1].output_tokens > 0  # about 4 characters per token
    assert rows[0].user.email == 'coach.demo@bgsu.edu'
    stored = json.dumps([[getattr(r, f.name) for f in AiUsage._meta.fields if f.name != 'created_at'] for r in rows], default=str)
    assert 'slant' not in stored and 'jordan' not in stored.lower()  # numbers only, no prompt or player text
    usage = c.get('/api/ai-usage').json()
    assert usage['today']['calls'] == 2 and usage['month']['tokens'] == 1280 + rows[1].input_tokens + rows[1].output_tokens
    assert usage['budget'] is None and usage['remaining'] is None and usage['warning'] is False
    assert usage['by_feature'][0]['feature'] == 'Transcript clean-up'
    assert send(c, 'patch', '/api/settings', {'ai_budget': {'monthly_tokens': 5}}).status_code == 422
    send(c, 'patch', '/api/settings', {'ai_budget': {'monthly_tokens': 1500}})
    usage = c.get('/api/ai-usage').json()
    assert usage['budget'] == 1500 and usage['warning'] is True and usage['remaining'] == max(0, 1500 - usage['month']['tokens'])
    send(c, 'patch', '/api/settings', {'ai_budget': {'monthly_tokens': 1_000_000}})
    assert c.get('/api/ai-usage').json()['warning'] is False
    assert signed_in('jordan').get('/api/ai-usage').status_code == 403
