from django.urls import path

from . import views

urlpatterns = [
    path('api/me', views.me),
    path('api/me/homework', views.homework),
    path('api/me/calendar', views.calendar),
    path('api/me/notes', views.notes),
    path('api/me/notes/<int:note_id>', views.note),
    path('api/me/films', views.films),
    path('api/me/strategy', views.boards),
    path('api/me/strategy/<str:board_id>', views.board),
    path('api/team/shares', views.team_shares),
    path('api/team/shares/<str:kind>/<str:item_id>', views.share),
]
