from django.urls import path, re_path

from . import views

urlpatterns = [
    path('api/players', views.players),
    re_path(r'^api/players/(?P<player_id>p\d+)$', views.player),
    re_path(r'^api/players/(?P<player_id>p\d+)/next-season$', views.next_season),
]
