"""Moves events and played lists from the old tables into the Django models (same ids), or installs the sample week
when there was no schedule yet. The old tables stay untouched as a backup."""
from django.db import migrations

EVENT_COLS = ('id', 'type', 'title', 'start_at', 'duration_min', 'audience', 'note', 'repeat_weekly', 'repeat_until', 'meeting_id',
              'created_at', 'opponent', 'home_away', 'location', 'focus', 'todo', 'done_at')


def copy(apps, schema_editor):
    conn = schema_editor.connection
    with conn.cursor() as cur:
        tables = set(conn.introspection.table_names(cur))
        seeded_before = False
        if 'events' in tables:
            have = {c.name for c in conn.introspection.get_table_description(cur, 'events')}
            cols = [c for c in EVENT_COLS if c in have]
            cur.execute(f'INSERT INTO schedule_event ({", ".join(cols)}) SELECT {", ".join(cols)} FROM events')
            cur.execute('UPDATE schedule_event SET todo = 0 WHERE todo IS NULL')
            cur.execute('UPDATE schedule_event SET repeat_weekly = 0 WHERE repeat_weekly IS NULL')
            cur.execute('UPDATE schedule_event SET duration_min = 60 WHERE duration_min IS NULL')
        if 'game_lists' in tables:
            cur.execute('INSERT INTO schedule_gamelist (event_id, game_date, saved_at) SELECT event_id, game_date, saved_at FROM game_lists '
                        'WHERE event_id IN (SELECT id FROM schedule_event)')
        if 'game_players' in tables:
            cur.execute('INSERT INTO schedule_gameplayer (event_id, game_date, player_id) SELECT event_id, game_date, player_id FROM game_players '
                        'WHERE event_id IN (SELECT id FROM schedule_event)')
        if 'settings' in tables:
            cur.execute("SELECT 1 FROM settings WHERE key = 'schedule_seeded'")
            seeded_before = cur.fetchone() is not None
        cur.execute('SELECT COUNT(*) FROM schedule_event')
        empty = cur.fetchone()[0] == 0
    if empty and not seeded_before:
        from schedule.service import seed_schedule
        seed_schedule()


class Migration(migrations.Migration):
    dependencies = [('schedule', '0001_initial'), ('features', '0002_reused_tables')]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
