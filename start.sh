#!/bin/sh
# Container start: reset the demo to fresh made-up data (DEMO_MODE=1) or just migrate, then serve on $PORT.
set -e
cd /app/backend_django
if [ "$DEMO_MODE" = "1" ]; then
  python manage.py reset_demo
else
  python manage.py migrate --noinput
fi
exec daphne -b 0.0.0.0 -p "${PORT:-10000}" --proxy-headers falcon.asgi:application
