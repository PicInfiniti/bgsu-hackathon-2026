"""Team chat as Django models (same rules as the FastAPI version):
members only (coaches too), new members see messages from when they joined, encrypted at rest."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from accounts.fields import EncryptedTextField


class Chat(models.Model):
    KINDS = (('direct', '1-on-1'), ('group', 'Group'))
    kind = models.CharField(max_length=10, choices=KINDS)
    name = EncryptedTextField(blank=True, default='')
    direct_key = models.CharField(max_length=40, unique=True, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(default=timezone.now)


class Member(models.Model):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chat_memberships')
    owner = models.BooleanField(default=False)
    since_message = models.BigIntegerField(default=0)   # new members don't see older history
    last_read = models.BigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['chat', 'user'], name='one_membership')]


class Message(models.Model):
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='messages')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    body = EncryptedTextField(blank=True, default='')
    attachment = EncryptedTextField(null=True, blank=True)   # JSON {kind, id, title}
    system = models.BooleanField(default=False)              # call lines like "Video call · 3 min"
    deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=['chat', 'id'])]


class Block(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'blocked'], name='one_block')]


class Report(models.Model):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='reports')
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    reason = EncryptedTextField(blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now)
    resolved = models.BooleanField(default=False)
