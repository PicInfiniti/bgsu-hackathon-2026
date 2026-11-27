"""The 39-case Ask Aivana check, through the Django version (Demo mode, no AI call). Every case must pass."""
import pytest
from django.conf import settings

pytestmark = pytest.mark.django_db(transaction=True)


def test_all_39_assistant_cases_pass_on_django():
    from ai.management.commands.eval_assistant import run_cases
    rows, _ = run_cases()
    failed = [(r['question'], r['fails'], r['reply']) for r in rows if not r['passed']]
    assert len(rows) == 39 and not failed, failed
    assert settings.DEMO_PASSWORD  # signed in as the demo coach
