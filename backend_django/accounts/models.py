"""Accounts: teams, users (coach or player) and invite codes.

- The ROLE comes from the account, never from the sign-in page toggle.
- Emails and names are encrypted at rest; sign-in looks the email up by a SHA-256 hash (email_key).
- Passwords are hashed with Argon2 (settings.PASSWORD_HASHERS).
"""
import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from .fields import EncryptedTextField

ROLES = (('coach', 'Coach'), ('player', 'Player'))
# Guided tours each role can see; finished or closed is remembered on the account (not on the computer).
TOURS_BY_ROLE = {'coach': ('coach', 'film', 'playboard'), 'player': ('player',)}
TOUR_STATES = ('done', 'dismissed')
INVITE_DAYS = 14
CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def email_key(email):
    return hashlib.sha256(email.strip().lower().encode('utf-8')).hexdigest()


class Team(models.Model):
    id = models.SlugField(primary_key=True, max_length=40)
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password, role='player', player_id=None, name='', team=None, **extra):
        if role not in dict(ROLES):
            raise ValueError('Unknown role.')
        email = email.strip().lower()
        user = self.model(email_key=email_key(email), email=email, name=name or '', role=role, player_id=player_id,
                          team=team or Team.objects.get_or_create(id='falcons', defaults={'name': 'Falcons'})[0], **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra):
        return self.create_user(email, password, role='coach', is_staff=True, is_superuser=True, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    email_key = models.CharField(max_length=64, unique=True, editable=False)
    email = EncryptedTextField()
    name = EncryptedTextField(blank=True, default='')
    role = models.CharField(max_length=10, choices=ROLES)
    player_id = models.CharField(max_length=20, null=True, blank=True, help_text='Roster id (e.g. p02) for player accounts')
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name='members')
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False, help_text='May open the admin (coaches only)')
    date_joined = models.DateTimeField(default=timezone.now)
    tours = models.JSONField(default=dict, blank=True, help_text='Guided tours this account finished or closed, e.g. {"coach": "done"}')

    objects = UserManager()
    USERNAME_FIELD = 'email_key'
    REQUIRED_FIELDS = []

    class Meta:
        constraints = [models.UniqueConstraint(fields=['player_id'], condition=models.Q(player_id__isnull=False), name='one_account_per_player')]

    def __str__(self):
        return f"{self.name or 'Account'} ({self.get_role_display()})"

    def public(self):
        return {'id': self.id, 'email': self.email, 'name': self.name or None, 'role': self.role, 'player_id': self.player_id,
                'team_id': self.team_id, 'active': self.is_active,
                'tours': dict(self.tours or {})}


class Invite(models.Model):
    code = models.CharField(primary_key=True, max_length=20)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    player_id = models.CharField(max_length=20, null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='invites_made')
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)
    used_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    @staticmethod
    def new_code():
        return 'FALCON-' + ''.join(secrets.choice(CODE_ALPHABET) for _ in range(6))

    @classmethod
    def create(cls, coach, player_id=None):
        return cls.objects.create(code=cls.new_code(), team=coach.team, player_id=player_id, created_by=coach,
                                  expires_at=timezone.now() + timedelta(days=INVITE_DAYS))

    @property
    def state(self):
        if self.revoked:
            return 'revoked'
        if self.used_by_id:
            return 'used'
        return 'expired' if self.expires_at < timezone.now() else 'open'

    def public(self):
        return {'code': self.code, 'player_id': self.player_id, 'created_at': self.created_at.isoformat(),
                'expires_at': self.expires_at.isoformat(), 'state': self.state}
