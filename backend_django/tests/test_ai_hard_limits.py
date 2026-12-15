"""$0 budget: hard AI limits come only from the server's environment, stop calls before anything is sent, fail
closed, cannot be lifted from the app's Settings, and the online demo makes no AI calls at all unless the server
explicitly allows it with both limits set."""
import json
from unittest.mock import patch

import pytest
from django.test import override_settings

from ai.models import AiUsage
from backend import aivana
from tests.test_ai_usage import aivana_answer, send, signed_in

pytestmark = pytest.mark.django_db(transaction=True)
QUESTION = {'text': 'number two jordan needs to run the slant', 'mode': 'live'}


def live_coach():
    c = signed_in('coach')
    send(c, 'patch', '/api/settings', {'privacy': {'private_mode': False}})
    return c


def test_hard_limit_stops_calls_and_cannot_be_lifted_from_settings():
    c = live_coach()
    with patch.dict('os.environ', {'AIVANA_API_KEY': 'test-only'}), override_settings(AI_HARD_LIMIT_TOKENS=2000, AI_DAILY_LIMIT_TOKENS=None):
        with patch.object(aivana, '_send', side_effect=aivana_answer()) as sent:
            send(c, 'post', '/api/notes/clean-transcript', QUESTION)   # sent: 1280 tokens counted
            send(c, 'post', '/api/notes/clean-transcript', QUESTION)   # sent: 2560, now over the limit
            assert AiUsage.objects.count() == 2
            stopped = send(c, 'post', '/api/notes/clean-transcript', QUESTION)
            assert sent.call_count == 2                                    # the third call was never sent
            assert stopped.status_code == 402 and 'free AI allowance' in stopped.json()['detail']
            send(c, 'patch', '/api/settings', {'ai_budget': {'monthly_tokens': 10_000_000}})   # a visitor raises the budget...
            assert send(c, 'post', '/api/notes/clean-transcript', QUESTION).status_code == 402  # ...the hard limit still holds
            assert sent.call_count == 2
    assert c.get('/api/notes').status_code == 200   # the rest of the app keeps working


def test_daily_limit_and_fail_closed():
    c = live_coach()
    AiUsage.objects.create(feature='x', endpoint='x', input_tokens=900, output_tokens=200)
    with patch.dict('os.environ', {'AIVANA_API_KEY': 'test-only'}), patch.object(aivana, '_send', side_effect=aivana_answer()) as sent:
        with override_settings(AI_HARD_LIMIT_TOKENS=None, AI_DAILY_LIMIT_TOKENS=1000):
            assert send(c, 'post', '/api/notes/clean-transcript', QUESTION).status_code == 402
        with override_settings(AI_HARD_LIMIT_TOKENS=10**9, AI_DAILY_LIMIT_TOKENS=None), \
                patch.object(AiUsage.objects, 'all', side_effect=RuntimeError('database trouble')):
            assert send(c, 'post', '/api/notes/clean-transcript', QUESTION).status_code == 402   # cannot count -> do not spend
        assert not sent.called


@pytest.mark.parametrize('allowed, hard, daily, sends', [
    (False, 10**9, 10**9, False),   # demo: AI not allowed
    (True, None, 10**9, False),     # allowed, but a limit is missing
    (True, 10**9, None, False),
    (True, 10**9, 10**9, True),     # allowed with both limits
])
def test_demo_makes_no_ai_calls_unless_explicitly_allowed_with_limits(allowed, hard, daily, sends):
    with override_settings(DEMO_MODE=True, DEMO_AI_ALLOWED=allowed, AI_HARD_LIMIT_TOKENS=hard, AI_DAILY_LIMIT_TOKENS=daily), \
            patch.object(aivana, 'private_mode', return_value=False), patch.dict('os.environ', {'AIVANA_API_KEY': 'test-only'}), \
            patch.object(aivana, '_send', side_effect=aivana_answer()) as sent:
        try:
            aivana.open_request('/chat', {'messages': []})
        except aivana.AivanaError as error:
            assert error.status == 402 and getattr(error, 'reason', None) == 'demo'
        assert sent.called is sends
