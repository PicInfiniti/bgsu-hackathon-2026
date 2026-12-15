from django.urls import path

from . import views

urlpatterns = [
    path('api/health', views.health),
    path('api/auth/csrf', views.csrf),
    path('api/auth/login', views.login_view),
    path('api/auth/demo', views.demo_view),
    path('api/auth/demo/reset', views.demo_reset_view),
    path('api/auth/join', views.join_view),
    path('api/auth/logout', views.logout_view),
    path('api/auth/me', views.me_view),
    path('api/auth/tour', views.tour_view),
    path('api/team/accounts', views.team_accounts),
    path('api/team/accounts/<int:user_id>', views.link_account),
    path('api/team/invites', views.invites),
    path('api/team/invites/<str:code>/revoke', views.revoke_invite),
]
