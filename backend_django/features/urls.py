from django.urls import re_path

from . import bridge

urlpatterns = [
    # Everything under /api/ that Django does not serve natively yet (see bridge.py and PARITY.md).
    re_path(r'^api/(?P<rest>.+)$', bridge.dispatch),
]
