"""Creates the tables of the areas not yet moved to Django models (meetings, notes, schedule, film, strategy, roster),
using their own tested schema code, so `python manage.py migrate` sets up the complete database.
Each later step replaces one area with Django models and a data-moving migration (see PARITY.md)."""
from pathlib import Path

from django.db import migrations


def create(apps, schema_editor):
    if schema_editor.connection.vendor != 'sqlite':
        raise RuntimeError('Until every area is a Django model, the reused tables need SQLite (see PARITY.md).')
    from django.conf import settings
    from backend.core import Store
    from backend.film import FilmRoom
    from backend.notebook_routes import create_notebook
    from backend.roster import Roster
    db = Path(schema_editor.connection.settings_dict['NAME'])
    if str(db) in (':memory:', '') or 'mode=memory' in str(db):
        return  # an in-memory test database: the tests point the reused modules at their own file
    Store(db)
    create_notebook(db)
    Roster(db)
    FilmRoom(db, settings.REPO_DIR / 'data' / 'film')


class Migration(migrations.Migration):
    dependencies = [('features', '0001_initial')]
    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
