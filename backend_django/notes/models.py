"""The coach's notebook as Django models: notes (encrypted), versions, pen strokes, photo/ink attachments, folders,
settings and the bell's notifications. Timestamps stay ISO text, exactly as the app has always sent them."""
from django.db import models

from accounts.fields import EncryptedJSONField, EncryptedTextField

NOTEBOOKS = ('personal', 'player_meetings', 'team_strategy')


class Folder(models.Model):
    name = models.CharField(max_length=40)
    archived_at = models.CharField(max_length=40, null=True, blank=True)
    created_at = models.CharField(max_length=40, null=True, blank=True)


class Note(models.Model):
    notebook = models.CharField(max_length=20, choices=[(n, n) for n in NOTEBOOKS])
    title = EncryptedTextField(blank=True, default='')
    body = EncryptedTextField(blank=True, default='')
    input_method = models.CharField(max_length=10, default='type')
    meeting_id = models.CharField(max_length=100, null=True, blank=True)
    summary = EncryptedJSONField(null=True, blank=True)
    note_date = models.CharField(max_length=10)
    created_at = models.CharField(max_length=40)
    updated_at = models.CharField(max_length=40, db_index=True)
    player_id = models.CharField(max_length=20, null=True, blank=True)
    segments = EncryptedJSONField(null=True, blank=True)
    folder = models.ForeignKey(Folder, null=True, blank=True, on_delete=models.SET_NULL, related_name='notes')


class NoteVersion(models.Model):
    SOURCES = ('typing', 'save', 'convert', 'aivana_fix', 'restore')
    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name='versions')
    body = EncryptedTextField(blank=True, default='')
    created_at = models.CharField(max_length=40)
    source = models.CharField(max_length=20)


class NoteAttachment(models.Model):
    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name='attachments')
    kind = models.CharField(max_length=10)          # ink or photo
    path = models.CharField(max_length=500)
    created_at = models.CharField(max_length=40)


class InkStroke(models.Model):
    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name='strokes')
    seq = models.IntegerField()
    color = models.CharField(max_length=20)
    points = models.JSONField()


class Setting(models.Model):
    key = models.CharField(primary_key=True, max_length=40)
    value = models.JSONField()


class Notification(models.Model):
    key = models.CharField(max_length=200, unique=True)
    kind = models.CharField(max_length=20)
    text = EncryptedTextField()          # may name a player
    link = models.CharField(max_length=200, blank=True, default='')
    created_at = models.CharField(max_length=40)
    read_at = models.CharField(max_length=40, null=True, blank=True)
