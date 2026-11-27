"""Moves the film room from the old tables into the Django models (same ids). Film notes stay encrypted as they were;
written summaries and skill-check reasons are encrypted on the way. The old tables stay untouched as a backup."""
from django.db import migrations


def copy(apps, schema_editor):
    from backend.security import seal
    conn = schema_editor.connection
    with conn.cursor() as cur:
        tables = set(conn.introspection.table_names(cur))

        def run(sql, needs):
            if all(t in tables for t in needs):
                cur.execute(sql)
        run('INSERT INTO film_film (id, title, source_type, source_ref, link_kind, embed_id, kind, film_date, opponent, meeting_id, assigned_to, status, description, size_bytes, created_at, updated_at) '
            "SELECT id, title, source_type, source_ref, link_kind, embed_id, kind, film_date, opponent, meeting_id, assigned_to, COALESCE(status, 'todo'), description, size_bytes, created_at, updated_at FROM films", ['films'])
        run('INSERT INTO film_filmplayer (film_id, player_id) SELECT film_id, player_id FROM film_players WHERE film_id IN (SELECT id FROM film_film)', ['film_players'])
        run('INSERT INTO film_clip (id, film_id, start_s, end_s, label, quarter, down, distance, field_zone, hash, play_type, formation, result, tags, player_ids, created_at) '
            "SELECT id, film_id, start_s, end_s, label, quarter, down, distance, field_zone, hash, play_type, formation, result, COALESCE(tags_json, '[]'), COALESCE(player_ids_json, '[]'), created_at "
            'FROM clips WHERE film_id IN (SELECT id FROM film_film)', ['clips'])
        run("INSERT INTO film_playlist (id, title, kind, filter, created_at) SELECT id, title, kind, COALESCE(filter_json, 'null'), created_at FROM playlists", ['playlists'])
        run('INSERT INTO film_playlistclip (playlist_id, clip_id, sort) SELECT playlist_id, clip_id, sort FROM playlist_clips '
            'WHERE playlist_id IN (SELECT id FROM film_playlist) AND clip_id IN (SELECT id FROM film_clip)', ['playlist_clips'])
        run('INSERT INTO film_filmnote (id, film_id, clip_id, t_seconds, text, tags, tone, show_in_pack, created_at) '
            "SELECT id, film_id, CASE WHEN clip_id IN (SELECT id FROM film_clip) THEN clip_id END, t_seconds, text, COALESCE(tags_json, '[]'), tone, COALESCE(show_in_pack, 0), created_at "
            'FROM film_notes WHERE film_id IN (SELECT id FROM film_film)', ['film_notes'])
        run('INSERT INTO film_filmnoteplayer (film_note_id, player_id) SELECT film_note_id, player_id FROM film_note_players WHERE film_note_id IN (SELECT id FROM film_filmnote)', ['film_note_players'])
        run('INSERT INTO film_quickgrade (id, clip_id, player_id, result, technique, effort, reason, created_at) '
            'SELECT id, clip_id, player_id, result, technique, effort, reason, created_at FROM quick_grades WHERE clip_id IN (SELECT id FROM film_clip)', ['quick_grades'])
        run('INSERT INTO film_playdiagram (id, title, template, schema_version, drawing, preview_png_path, background_path, meeting_id, note_id, film_id, t_seconds, remember, alt_text, tags, created_at, updated_at) '
            "SELECT id, title, COALESCE(template, 'play'), COALESCE(schema_version, 1), objects_json, preview_png_path, background_path, meeting_id, note_id, "
            "CASE WHEN film_id IN (SELECT id FROM film_film) THEN film_id END, t_seconds, remember, alt_text, COALESCE(tags_json, '[]'), created_at, updated_at FROM play_diagrams", ['play_diagrams'])
        run('INSERT INTO film_diagramplayer (diagram_id, player_id) SELECT diagram_id, player_id FROM diagram_players WHERE diagram_id IN (SELECT id FROM film_playdiagram)', ['diagram_players'])
        run('INSERT INTO film_positionskill (position, skill, sort) SELECT position, skill, sort FROM position_skills', ['position_skills'])
        run('INSERT INTO film_filmpack (id, token, title, audience_kind, audience_ref, items, include_scores, due_date, expires_at, revoked_at, created_at, first_opened_at, last_opened_at, watched_at) '
            'SELECT id, token, title, audience_kind, audience_ref, items_json, COALESCE(include_scores, 0), due_date, expires_at, revoked_at, created_at, first_opened_at, last_opened_at, watched_at FROM film_packs', ['film_packs'])
        if 'film_summaries' in tables:
            cur.execute('SELECT film_id, player_id, coaching_points, work_on, summary, updated_at FROM film_summaries WHERE film_id IN (SELECT id FROM film_film)')
            for film_id, pid, points, work_on, summary, updated in cur.fetchall():
                cur.execute('INSERT INTO film_filmsummary (film_id, player_id, coaching_points, work_on, summary, updated_at) VALUES (%s, %s, %s, %s, %s, %s)',
                            [film_id, pid, seal(points) if points else points, seal(work_on) if work_on else work_on, seal(summary) if summary else summary, updated])
        if 'skill_checks' in tables:
            cur.execute('SELECT id, player_id, skill, score, why, source_kind, source_ref, check_date, created_at FROM skill_checks')
            for row in cur.fetchall():
                row = list(row)
                row[4] = seal(row[4] or '')
                cur.execute('INSERT INTO film_skillcheck (id, player_id, skill, score, why, source_kind, source_ref, check_date, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)', row)
    from film.room import seed_position_skills
    seed_position_skills()


class Migration(migrations.Migration):
    dependencies = [('film', '0001_initial'), ('features', '0002_reused_tables')]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
