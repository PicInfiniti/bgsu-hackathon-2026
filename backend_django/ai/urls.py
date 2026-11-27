from django.urls import path

from . import views

urlpatterns = [
    path('api/notes/transcribe', views.transcribe),
    path('api/notes/clean-transcript', views.clean_transcript),
]
