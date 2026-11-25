"""The editable roster as a Django model. The synthetic players (data/demo.json) are the starting point; a row here
stores an added player or edits to one (same id), so meetings, homework, film notes and drawings stay linked.
Players are never deleted, only marked inactive. Names, nickname and photo are encrypted at rest."""
from django.db import models
from django.utils import timezone

from accounts.fields import EncryptedTextField


class Player(models.Model):
    id = models.CharField(primary_key=True, max_length=20)          # p01 … p99
    first_name = EncryptedTextField()
    last_name = EncryptedTextField()
    number = models.IntegerField(null=True)
    position = models.CharField(max_length=10, blank=True, default='')
    position_group = models.CharField(max_length=10, blank=True, default='')
    nickname = EncryptedTextField(null=True, blank=True)
    photo = EncryptedTextField(null=True, blank=True)
    season = models.CharField(max_length=4, blank=True, default='')
    active = models.BooleanField(default=True)
    class_year = models.CharField(max_length=30, null=True, blank=True)
    height = models.CharField(max_length=10, null=True, blank=True)
    weight = models.CharField(max_length=10, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.id} #{self.number}'
