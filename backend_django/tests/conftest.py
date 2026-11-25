"""Test setup: the reused modules get their own throw-away SQLite file (Django's test database is separate)."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix='falcon-django-tests-')
os.environ['COACH_DB_PATH'] = str(Path(_tmp) / 'reused.sqlite3')
os.environ['COACH_FILM_DIR'] = str(Path(_tmp) / 'film')
os.environ.setdefault('FALCON_TESTING', '1')

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def demo_accounts(request):
    """The demo accounts from migration 0002 (flushed by transactional tests, so made again when missing)."""
    if 'django_db' not in [m.name for m in request.node.iter_markers()]:
        return
    request.getfixturevalue('transactional_db' if any(m.kwargs.get('transaction') for m in request.node.iter_markers('django_db')) else 'db')
    from django.conf import settings
    from accounts.models import User
    if not User.objects.exists():
        for email, role, pid, name, staff in [('coach.demo@bgsu.edu', 'coach', None, 'Demo Coach', True),
                                              ('jordan.demo@bgsu.edu', 'player', 'p02', 'Jordan Ellis', False),
                                              ('taylor.demo@bgsu.edu', 'player', 'p06', 'Taylor Hayes', False)]:
            User.objects.create_user(email, settings.DEMO_PASSWORD, role, pid, name, is_staff=staff)
    from meetings.models import Meeting
    if not Meeting.objects.exists():
        from meetings.store import seed_pack
        seed_pack()  # the practice-pack meetings from migration meetings/0002 (flushed by transactional tests)
