"""Moves notes, versions, pen strokes, attachments, folders, settings and notifications from the old tables into the
Django models (same ids). Encrypted values are copied as they are; JSON columns keep their encrypted JSON.
Notification text (which can name a player) is encrypted on the way. The old tables stay untouched as a backup."""
import json

from django.db import migrations


def copy(apps, schema_editor):
    from backend.security import seal
    conn = schema_editor.connection
    with conn.cursor() as cur:
        tables = set(conn.introspection.table_names(cur))

        def cols(table):
            return {c.name for c in conn.introspection.get_table_description(cur, table)}
        if 'folders' in tables:
            cur.execute('INSERT INTO notes_folder (id, name, archived_at, created_at) SELECT id, name, archived_at, created_at FROM folders')
        if 'notes' in tables:
            have = cols('notes')
            seg = 'segments_json' if 'segments_json' in have else 'NULL'
            folder = 'folder_id' if 'folder_id' in have else 'NULL'
            player = 'player_id' if 'player_id' in have else 'NULL'
            cur.execute(f"INSERT INTO notes_note (id, notebook, title, body, input_method, meeting_id, summary, note_date, created_at, updated_at, player_id, segments, folder_id) "
                        f"SELECT id, notebook, COALESCE(title, ''), COALESCE(body, ''), COALESCE(input_method, 'type'), meeting_id, summary_json, note_date, "
                        f"created_at, updated_at, {player}, {seg}, {folder} FROM notes")
        if 'note_versions' in tables:
            cur.execute('INSERT INTO notes_noteversion (id, note_id, body, created_at, source) SELECT id, note_id, COALESCE(body, \'\'), created_at, source FROM note_versions '
                        'WHERE note_id IN (SELECT id FROM notes_note)')
        if 'note_attachments' in tables:
            cur.execute('INSERT INTO notes_noteattachment (id, note_id, kind, path, created_at) SELECT id, note_id, kind, path, created_at FROM note_attachments '
                        'WHERE note_id IN (SELECT id FROM notes_note)')
        if 'ink_strokes' in tables:
            cur.execute('INSERT INTO notes_inkstroke (id, note_id, seq, color, points) SELECT id, note_id, seq, color, points_json FROM ink_strokes '
                        'WHERE note_id IN (SELECT id FROM notes_note)')
        if 'settings' in tables:
            cur.execute('SELECT key, value FROM settings')
            for key, value in cur.fetchall():
                cur.execute('INSERT INTO notes_setting (key, value) VALUES (%s, %s)', [key, value if value.strip()[:1] in '{["tfn0123456789-' else json.dumps(value)])
        if 'notifications' in tables:
            cur.execute('SELECT id, key, kind, text, link, created_at, read_at FROM notifications')
            for row in cur.fetchall():
                rid, key, kind, text, link, created, read = row
                cur.execute('INSERT INTO notes_notification (id, key, kind, text, link, created_at, read_at) VALUES (%s, %s, %s, %s, %s, %s, %s)',
                            [rid, key, kind, seal(text or ''), link or '', created or '', read])


class Migration(migrations.Migration):
    dependencies = [('notes', '0001_initial'), ('features', '0002_reused_tables')]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
