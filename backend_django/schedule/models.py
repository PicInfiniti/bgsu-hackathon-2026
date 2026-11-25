"""The schedule as Django models: events (practices, games, film, lifts, coach to-dos) and who played in official games."""
from django.db import models

EVENT_TYPES = ('game', 'practice', 'scrimmage', 'film', 'meeting', 'lift', 'walkthrough', 'note', 'other')


class Event(models.Model):
    type = models.CharField(max_length=20, choices=[(t, t) for t in EVENT_TYPES])
    title = models.CharField(max_length=160)
    start_at = models.CharField(max_length=16)                 # 2026-11-24T15:30, local time (as the app has always stored it)
    duration_min = models.IntegerField(default=60)
    audience = models.CharField(max_length=20, null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    repeat_weekly = models.IntegerField(default=0)
    repeat_until = models.CharField(max_length=10, null=True, blank=True)
    meeting_id = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.CharField(max_length=40, null=True, blank=True)
    opponent = models.CharField(max_length=80, null=True, blank=True)
    home_away = models.CharField(max_length=10, null=True, blank=True)
    location = models.CharField(max_length=120, null=True, blank=True)
    focus = models.CharField(max_length=200, null=True, blank=True)
    todo = models.IntegerField(default=0)
    done_at = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        ordering = ['start_at', 'id']

    COLUMNS = ('id', 'type', 'title', 'start_at', 'duration_min', 'audience', 'note', 'repeat_weekly', 'repeat_until', 'meeting_id',
               'created_at', 'opponent', 'home_away', 'location', 'focus', 'todo', 'done_at')

    def as_dict(self):
        return {c: getattr(self, c) for c in self.COLUMNS}


class GameList(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='game_lists')
    game_date = models.CharField(max_length=10)
    saved_at = models.CharField(max_length=40)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['event', 'game_date'], name='one_list_per_game')]


class GamePlayer(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='+')
    game_date = models.CharField(max_length=10)
    player_id = models.CharField(max_length=20)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['event', 'game_date', 'player_id'], name='played_once')]
