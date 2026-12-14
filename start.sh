#!/bin/sh
# Container start: reset the demo to fresh made-up data (DEMO_MODE=1) or just migrate, then serve on $PORT.
set -e
cd /app/backend_django
if [ "$DEMO_MODE" = "1" ]; then
  # The demo is re-seeded at every start, so a fresh throw-away key encrypts its made-up data at rest too.
  if [ -z "$DATA_ENCRYPTION_KEY" ]; then
    DATA_ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
    export DATA_ENCRYPTION_KEY
  fi
  python manage.py reset_demo
else
  python manage.py migrate --noinput
fi
exec daphne -b 0.0.0.0 -p "${PORT:-10000}" --proxy-headers falcon.asgi:application
