"""Moves strategy boards from the old table into the Django model (encrypted documents copied as they are)."""
from django.db import migrations


def copy(apps, schema_editor):
    from backend.security import load
    conn = schema_editor.connection
    with conn.cursor() as cur:
        if 'strategy_boards' not in set(conn.introspection.table_names(cur)):
            return
        cur.execute('SELECT id, body, revision FROM strategy_boards')
        for board_id, body, revision in cur.fetchall():
            cur.execute('INSERT INTO boards_board (id, body, revision, updated_at) VALUES (%s, %s, %s, %s)',
                        [board_id, body, revision, load(body).get('updated_at') or ''])


class Migration(migrations.Migration):
    dependencies = [('boards', '0001_initial'), ('features', '0002_reused_tables')]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
