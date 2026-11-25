"""Moves roster rows from the old `players` table (made by the reused code) into the Django model.
Encrypted values are copied as they are (same key, same format). The old table is kept, untouched, as a backup."""
from django.db import migrations

COLS = ('id', 'first_name', 'last_name', 'number', 'position', 'position_group', 'nickname', 'photo', 'season', 'active',
        'class_year', 'height', 'weight', 'created_at', 'updated_at')


def copy(apps, schema_editor):
    conn = schema_editor.connection
    with conn.cursor() as cur:
        tables = set(conn.introspection.table_names(cur))
        if 'players' not in tables:
            return
        have = {c.name for c in conn.introspection.get_table_description(cur, 'players')}
        cols = [c for c in COLS if c in have]
        cur.execute(f'SELECT {", ".join(cols)} FROM players')
        rows = cur.fetchall()
        for row in rows:
            values = dict(zip(cols, row))
            values['active'] = bool(values.get('active', 1))
            values['created_at'] = values.get('created_at') or '2026-11-25T00:00:00+00:00'
            values['updated_at'] = values.get('updated_at') or values['created_at']
            names = list(values)
            cur.execute(f'INSERT INTO roster_player ({", ".join(names)}) VALUES ({", ".join(["%s"] * len(names))})', [values[n] for n in names])


class Migration(migrations.Migration):
    dependencies = [('roster', '0001_initial'), ('features', '0002_reused_tables')]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
