"""ASGI entry (Daphne): HTTP via Django, WebSockets via Channels (chat and calls are added in phase E)."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'falcon.settings')
django_app = get_asgi_application()

from channels.auth import AuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from django.urls import path  # noqa: E402

from chat.consumers import ChatConsumer  # noqa: E402
from falcon.demo_reset import start_nightly_reset  # noqa: E402

start_nightly_reset()  # online demo only (DEMO_MODE=1): fresh made-up data every night

# The socket is signed in with the same Django session cookie; the consumer checks the origin and membership.
application = ProtocolTypeRouter({
    'http': django_app,
    'websocket': AuthMiddlewareStack(URLRouter([path('api/chat/ws', ChatConsumer.as_asgi())])),
})
