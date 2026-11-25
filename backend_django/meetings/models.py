"""Meetings and their coach-approved records, as Django models.

A meeting keeps its records together in one encrypted document (the same shape the app has always used),
so nothing about approval, homework or timelines changes. Extraction drafts are kept apart and are never
shown as saved records until the coach approves them; every field change made during review is logged."""
from django.db import models

from accounts.fields import EncryptedJSONField


class Meeting(models.Model):
    id = models.CharField(primary_key=True, max_length=100)
    date = models.CharField(max_length=10, db_index=True)            # for sorting; everything else is encrypted
    source_note_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    body = EncryptedJSONField()                                        # title, attendees, note, items …

    class Meta:
        ordering = ['-date', '-id']


class ExtractionRun(models.Model):
    """An AI or demo extraction draft, kept until the coach approves it (then linked to the saved meeting)."""
    id = models.CharField(primary_key=True, max_length=100)
    body = EncryptedJSONField()
    saved_meeting_id = models.CharField(max_length=100, null=True, blank=True)


class RecordEdit(models.Model):
    """What the coach changed during review: added, edited, unchanged or deleted, field by field."""
    id = models.CharField(primary_key=True, max_length=100)
    meeting_id = models.CharField(max_length=100, db_index=True)
    extraction_id = models.CharField(max_length=100, null=True, blank=True)
    draft_id = models.CharField(max_length=100, null=True, blank=True)
    change_type = models.CharField(max_length=20)
    field_changes = EncryptedJSONField()
