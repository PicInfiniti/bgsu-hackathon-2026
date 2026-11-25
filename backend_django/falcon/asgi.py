"""ASGI entry (Daphne): HTTP via Django, WebSockets via Channels (chat and calls are added in phase E)."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'falcon.settings')
django_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter  # noqa: E402

application = ProtocolTypeRouter({'http': django_app})
