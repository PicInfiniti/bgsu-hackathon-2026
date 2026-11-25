from django.urls import path

from . import views

urlpatterns = [
    path('api/meta/categories', views.categories),
    path('api/meetings', views.meetings),
    path('api/extract', views.extract),
    path('api/notes/<int:note_id>/meeting', views.note_meeting),
    path('api/meetings/import', views.import_history),
    path('api/meetings/<str:meeting_id>/items/<str:item_id>', views.complete),
]
