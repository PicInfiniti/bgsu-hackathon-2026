"""The film room as Django models: films, clips, cut-ups, notes at a time (encrypted), quick grades, written summaries,
play diagrams, skill checks and film packs. Column names follow the app's JSON, so answers stay the same."""
from django.db import models

from accounts.fields import EncryptedTextField


class Film(models.Model):
    title = models.CharField(max_length=160)
    source_type = models.CharField(max_length=10)           # upload or link
    source_ref = models.CharField(max_length=600, null=True, blank=True)
    link_kind = models.CharField(max_length=20, null=True, blank=True)
    embed_id = models.CharField(max_length=40, null=True, blank=True)
    kind = models.CharField(max_length=10)
    film_date = models.CharField(max_length=10, null=True, blank=True)
    opponent = models.CharField(max_length=80, null=True, blank=True)
    meeting_id = models.CharField(max_length=100, null=True, blank=True)
    assigned_to = models.CharField(max_length=80, null=True, blank=True)
    status = models.CharField(max_length=20, default='todo')
    description = models.TextField(null=True, blank=True)
    size_bytes = models.BigIntegerField(null=True, blank=True)
    created_at = models.CharField(max_length=40, null=True, blank=True)
    updated_at = models.CharField(max_length=40, null=True, blank=True)

    COLUMNS = ('id', 'title', 'source_type', 'source_ref', 'link_kind', 'embed_id', 'kind', 'film_date', 'opponent', 'meeting_id',
               'assigned_to', 'status', 'description', 'size_bytes', 'created_at', 'updated_at')


class FilmPlayer(models.Model):
    film = models.ForeignKey(Film, on_delete=models.CASCADE, related_name='players')
    player_id = models.CharField(max_length=20)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['film', 'player_id'], name='film_player_once')]


class Clip(models.Model):
    film = models.ForeignKey(Film, on_delete=models.CASCADE, related_name='clips')
    start_s = models.FloatField()
    end_s = models.FloatField()
    label = models.CharField(max_length=120, null=True, blank=True)
    quarter = models.CharField(max_length=4, null=True, blank=True)
    down = models.IntegerField(null=True, blank=True)
    distance = models.CharField(max_length=40, null=True, blank=True)
    field_zone = models.CharField(max_length=40, null=True, blank=True)
    hash = models.CharField(max_length=2, null=True, blank=True)
    play_type = models.CharField(max_length=40, null=True, blank=True)
    formation = models.CharField(max_length=60, null=True, blank=True)
    result = models.CharField(max_length=120, null=True, blank=True)
    tags = models.JSONField(default=list)
    player_ids = models.JSONField(default=list)
    created_at = models.CharField(max_length=40, null=True, blank=True)

    COLUMNS = ('id', 'film_id', 'start_s', 'end_s', 'label', 'quarter', 'down', 'distance', 'field_zone', 'hash', 'play_type', 'formation',
               'result', 'created_at')


class Playlist(models.Model):
    title = models.CharField(max_length=120)
    kind = models.CharField(max_length=20)
    filter = models.JSONField(null=True, blank=True)
    created_at = models.CharField(max_length=40, null=True, blank=True)


class PlaylistClip(models.Model):
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name='entries')
    clip = models.ForeignKey(Clip, on_delete=models.CASCADE, related_name='+')
    sort = models.IntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['playlist', 'clip'], name='clip_once_per_playlist')]


class FilmNote(models.Model):
    film = models.ForeignKey(Film, on_delete=models.CASCADE, related_name='notes')
    clip = models.ForeignKey(Clip, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    t_seconds = models.FloatField()
    text = EncryptedTextField()
    tags = models.JSONField(default=list)
    tone = models.CharField(max_length=20, null=True, blank=True)
    show_in_pack = models.BooleanField(default=False)
    created_at = models.CharField(max_length=40, null=True, blank=True)


class FilmNotePlayer(models.Model):
    film_note = models.ForeignKey(FilmNote, on_delete=models.CASCADE, related_name='players')
    player_id = models.CharField(max_length=20)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['film_note', 'player_id'], name='note_player_once')]


class QuickGrade(models.Model):
    clip = models.ForeignKey(Clip, on_delete=models.CASCADE, related_name='grades')
    player_id = models.CharField(max_length=20)
    result = models.CharField(max_length=10)
    technique = models.IntegerField(null=True, blank=True)
    effort = models.IntegerField(null=True, blank=True)
    reason = models.CharField(max_length=140, null=True, blank=True)
    created_at = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['clip', 'player_id'], name='one_grade_per_player')]


class FilmSummary(models.Model):
    film = models.ForeignKey(Film, on_delete=models.CASCADE, related_name='summaries')
    player_id = models.CharField(max_length=20)
    coaching_points = EncryptedTextField(null=True, blank=True)
    work_on = EncryptedTextField(null=True, blank=True)
    summary = EncryptedTextField(null=True, blank=True)
    updated_at = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['film', 'player_id'], name='one_summary_per_player')]


class PlayDiagram(models.Model):
    title = models.CharField(max_length=120)
    template = models.CharField(max_length=10)
    schema_version = models.IntegerField(default=1)
    drawing = models.JSONField(default=list)          # the drawing objects (sent to the page as "objects")
    preview_png_path = models.CharField(max_length=300, null=True, blank=True)
    background_path = models.CharField(max_length=300, null=True, blank=True)
    meeting_id = models.CharField(max_length=100, null=True, blank=True)
    note_id = models.BigIntegerField(null=True, blank=True)
    film = models.ForeignKey(Film, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    t_seconds = models.FloatField(null=True, blank=True)
    remember = models.TextField(null=True, blank=True)
    alt_text = models.CharField(max_length=500, null=True, blank=True)
    tags = models.JSONField(default=list)
    created_at = models.CharField(max_length=40, null=True, blank=True)
    updated_at = models.CharField(max_length=40, null=True, blank=True)


class DiagramPlayer(models.Model):
    diagram = models.ForeignKey(PlayDiagram, on_delete=models.CASCADE, related_name='players')
    player_id = models.CharField(max_length=20)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['diagram', 'player_id'], name='diagram_player_once')]


class PositionSkill(models.Model):
    position = models.CharField(max_length=4)
    skill = models.CharField(max_length=60)
    sort = models.IntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['position', 'skill'], name='skill_once_per_room')]


class SkillCheck(models.Model):
    player_id = models.CharField(max_length=20, db_index=True)
    skill = models.CharField(max_length=60)
    score = models.IntegerField(null=True, blank=True)   # old 1-5 numbers are kept; new checks are written observations only
    why = EncryptedTextField()
    source_kind = models.CharField(max_length=20, null=True, blank=True)
    source_ref = models.CharField(max_length=120, null=True, blank=True)
    check_date = models.CharField(max_length=10)
    created_at = models.CharField(max_length=40, null=True, blank=True)


class FilmPack(models.Model):
    token = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=120)
    audience_kind = models.CharField(max_length=10)
    audience_ref = models.CharField(max_length=20)
    items = models.JSONField()
    include_scores = models.BooleanField(default=False)
    due_date = models.CharField(max_length=10, null=True, blank=True)
    expires_at = models.CharField(max_length=40)
    revoked_at = models.CharField(max_length=40, null=True, blank=True)
    created_at = models.CharField(max_length=40, null=True, blank=True)
    first_opened_at = models.CharField(max_length=40, null=True, blank=True)
    last_opened_at = models.CharField(max_length=40, null=True, blank=True)
    watched_at = models.CharField(max_length=40, null=True, blank=True)
