"""Moves meetings, extraction drafts and review logs from the old tables into the Django models.
Encrypted values are copied as they are (same key, same format); the date and source note are read once to index them.
When there were no meetings yet, the practice-pack examples are installed. The old tables stay untouched as a backup."""
from django.db import migrations


def copy(apps, schema_editor):
    from backend.security import load
    conn = schema_editor.connection
    with conn.cursor() as cur:
        tables = set(conn.introspection.table_names(cur))
        if 'meetings' in tables:
            cur.execute('SELECT id, body FROM meetings')
            for mid, body in cur.fetchall():
                meeting = load(body)
                cur.execute('INSERT INTO meetings_meeting (id, date, source_note_id, body) VALUES (%s, %s, %s, %s)',
                            [mid, meeting['date'], meeting.get('source_note_id'), body])
        if 'extraction_runs' in tables:
            cur.execute('INSERT INTO meetings_extractionrun (id, body, saved_meeting_id) SELECT id, body, saved_meeting_id FROM extraction_runs')
        if 'record_edits' in tables:
            cur.execute('INSERT INTO meetings_recordedit (id, meeting_id, extraction_id, draft_id, change_type, field_changes) '
                        'SELECT id, meeting_id, extraction_id, draft_id, change_type, field_changes FROM record_edits')
        cur.execute('SELECT COUNT(*) FROM meetings_meeting')
        empty = cur.fetchone()[0] == 0
    if empty:
        from meetings.store import seed_pack
        seed_pack()


class Migration(migrations.Migration):
    dependencies = [('meetings', '0001_initial'), ('features', '0002_reused_tables')]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
