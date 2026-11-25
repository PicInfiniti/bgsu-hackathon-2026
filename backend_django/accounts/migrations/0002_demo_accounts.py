"""The team and the synthetic demo accounts (same emails as the FastAPI version; password in README → Demo accounts).
Created only when there are no accounts yet."""
import hashlib

from django.contrib.auth.hashers import make_password
from django.db import migrations

DEMO = [('coach.demo@bgsu.edu', 'coach', None, 'Demo Coach', True),
        ('jordan.demo@bgsu.edu', 'player', 'p02', 'Jordan Ellis', False),
        ('taylor.demo@bgsu.edu', 'player', 'p06', 'Taylor Hayes', False)]


def seed(apps, schema_editor):
    from django.conf import settings
    from backend.security import seal
    Team, User = apps.get_model('accounts', 'Team'), apps.get_model('accounts', 'User')
    team, _ = Team.objects.get_or_create(id='falcons', defaults={'name': 'Falcons'})
    if User.objects.exists():
        return
    for email, role, player_id, name, staff in DEMO:
        # Historical models don't run custom field code, so encrypt here (same format as EncryptedTextField).
        User.objects.create(email_key=hashlib.sha256(email.encode()).hexdigest(), email=seal(email), name=seal(name), role=role,
                            player_id=player_id, team=team, is_staff=staff, password=make_password(settings.DEMO_PASSWORD))


class Migration(migrations.Migration):
    dependencies = [('accounts', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
