from django.urls import path, re_path

from . import views

urlpatterns = [
    path('api/notes', views.notes),
    path('api/notes/<int:note_id>', views.note),
    path('api/notes/<int:note_id>/attachments/<int:attachment_id>', views.attachment),
    path('api/notes/<int:note_id>/versions', views.versions),
    path('api/notes/<int:note_id>/versions/<int:version_id>/restore', views.restore),
    path('api/notes/<int:note_id>/move', views.move),
    path('api/folders', views.folders),
    path('api/folders/<int:folder_id>', views.folder),
    path('api/settings', views.settings),
    path('api/players/status', views.statuses),
    re_path(r'^api/players/(?P<player_id>[^/]+)/development$', views.development),
    path('api/notifications', views.notifications),
    path('api/notifications/read', views.read),
]
