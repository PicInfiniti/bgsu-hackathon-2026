"""Native Django models for the parts moved off the reused modules so far: sharing and a player's own notes."""
from django.db import models
from django.utils import timezone

from accounts.fields import EncryptedTextField

SHARE_KINDS = (('film', 'Film'), ('strategy', 'Strategy board'))


class Share(models.Model):
    """What the coach shared with players: audience is "team" or a list of roster player ids."""
    kind = models.CharField(max_length=10, choices=SHARE_KINDS)
    item_id = models.CharField(max_length=64)
    audience = models.JSONField()
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['kind', 'item_id'], name='one_share_per_item')]

    @classmethod
    def shared_with(cls, kind, player_id):
        return {s.item_id for s in cls.objects.filter(kind=kind) if s.audience == 'team' or player_id in (s.audience or [])}


class PlayerNote(models.Model):
    """A player's private notes: only that player can read them (the coach can't). Encrypted at rest."""
    player_id = models.CharField(max_length=20, db_index=True)
    body = EncryptedTextField()
    updated_at = models.DateTimeField(default=timezone.now)

    def public(self):
        return {'id': self.id, 'body': self.body, 'updated_at': self.updated_at.isoformat()}
