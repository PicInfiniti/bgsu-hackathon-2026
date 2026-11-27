"""Strategy boards as a Django model: the whole board is one encrypted document with a revision number,
so two windows can't silently overwrite each other."""
from django.db import models

from accounts.fields import EncryptedJSONField


class Board(models.Model):
    id = models.CharField(primary_key=True, max_length=40)
    body = EncryptedJSONField()
    revision = models.IntegerField()
    updated_at = models.CharField(max_length=40, db_index=True)
