from django.urls import path

from . import views

urlpatterns = [
    path('api/chat/call-config', views.call_config),
    path('api/chat/people', views.people),
    path('api/chat/chats', views.chats),
    path('api/chat/unread', views.unread),
    path('api/chat/direct', views.direct),
    path('api/chat/groups', views.groups),
    path('api/chat/chats/<int:chat_id>', views.one),
    path('api/chat/chats/<int:chat_id>/members', views.add_members),
    path('api/chat/chats/<int:chat_id>/members/<int:user_id>', views.remove_member),
    path('api/chat/chats/<int:chat_id>/messages', views.messages),
    path('api/chat/messages/<int:message_id>', views.delete),
    path('api/chat/messages/<int:message_id>/report', views.report),
    path('api/chat/block/<int:user_id>', views.block),
    path('api/chat/shareable', views.shareable),
    path('api/team/chat-reports', views.reports),
    path('api/team/chat-reports/<int:report_id>/resolve', views.resolve),
]
