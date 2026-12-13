"""Online demo only (DEMO_MODE=1): reset to fresh made-up data every night at DEMO_RESET_HOUR_UTC.

Render's free plan has no cron jobs, so a small background thread in the web server does it. The demo also starts
fresh every time the server starts or wakes up (start.sh runs reset_demo first).
"""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from django.conf import settings

log = logging.getLogger('django.request')
_started = False


def seconds_until(hour, now=None):
    now = now or datetime.now(timezone.utc)
    nxt = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += timedelta(days=1)
    return (nxt - now).total_seconds()


def _loop():
    from django.core.management import call_command
    from django.db import close_old_connections
    while True:
        time.sleep(seconds_until(settings.DEMO_RESET_HOUR_UTC))
        try:
            close_old_connections()
            call_command('reset_demo')
            from roster.service import apply
            apply()
        except Exception:  # keep serving even if one reset fails; the next start resets again
            log.exception('Nightly demo reset failed')
        finally:
            close_old_connections()


def start_nightly_reset():
    global _started
    if settings.DEMO_MODE and not _started:
        _started = True
        threading.Thread(target=_loop, name='demo-nightly-reset', daemon=True).start()
