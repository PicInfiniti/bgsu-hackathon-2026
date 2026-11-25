from django.urls import path

from . import views

urlpatterns = [
    path('api/events', views.events),
    path('api/events/upcoming', views.upcoming),
    path('api/events/export.ics', views.export_ics),
    path('api/schedule/search', views.search),
    path('api/schedule/checklist', views.checklist),
    path('api/events/<int:event_id>', views.event),
    path('api/events/<int:event_id>/played', views.played),
]
