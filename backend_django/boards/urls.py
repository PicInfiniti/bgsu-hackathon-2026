from django.urls import path

from . import views

urlpatterns = [
    path('api/strategy-boards', views.boards),
    path('api/strategy-boards/<str:board_id>', views.board),
]
