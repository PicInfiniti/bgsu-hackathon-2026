"""Kept as a step in the migration history only.

Earlier, this step created the tables of the areas that still ran the old (FastAPI-era) code through a bridge.
Every area now has its own Django models, created by its own migrations, so this step does nothing on a new database.
Databases made while the bridge existed still have those old tables; the areas' "from_old_tables" migrations copied
their rows, and the old tables are left untouched as a backup."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('features', '0001_initial')]
    operations = []
