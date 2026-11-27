from django.contrib import admin
from django.urls import include, path

from accounts.admin import coach_admin

urlpatterns = [
    path('admin/', coach_admin.urls),
    path('', include('ai.urls')),  # before notes: /api/notes/transcribe is not a note id
    path('', include('accounts.urls')),
    path('', include('features.native_urls')),
    path('', include('chat.urls')),
    path('', include('roster.urls')),
    path('', include('schedule.urls')),
    path('', include('meetings.urls')),
    path('', include('notes.urls')),
    path('', include('film.urls')),
    path('', include('boards.urls')),
    path('', include('features.urls')),  # the bridge: everything else under /api/, last
]
