"""Synthetic demo chats ("Wide Receivers" + coach <-> Jordan), only on an empty chat table with the demo accounts present."""
from django.db import migrations


def seed(apps, schema_editor):
    from chat.service import seed_demo
    seed_demo()


class Migration(migrations.Migration):
    dependencies = [('chat', '0001_initial'), ('accounts', '0002_demo_accounts')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
