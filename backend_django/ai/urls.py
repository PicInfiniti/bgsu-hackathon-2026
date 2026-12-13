from django.urls import path, re_path

from . import status, views

urlpatterns = [
    path('api/notes/transcribe', views.transcribe),
    path('api/notes/clean-transcript', views.clean_transcript),
    path('api/notes/<int:note_id>/summarize', views.summarize),
    path('api/assistant/message', views.assistant_message),
    path('api/assistant', views.player_ask),
    re_path(r'^api/players/(?P<player_id>[^/]+)/prep$', views.prep),
    path('api/voice/separate', views.voice_separate),
    path('api/ai-usage', views.ai_usage),
    path('api/ai/status', status.status_view),
]
