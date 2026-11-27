"""One row per Aivana call: numbers only (no prompt, answer or player text)."""
from django.conf import settings
from django.db import models
from django.utils import timezone


class AiUsage(models.Model):
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    feature = models.CharField(max_length=40)
    endpoint = models.CharField(max_length=40)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    cached_tokens = models.IntegerField(default=0)
    credits = models.FloatField(default=0)
    estimated = models.BooleanField(default=False)   # True when Aivana sent no usage numbers (about 4 characters per token)
