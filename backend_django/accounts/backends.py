"""Sign in with an email (looked up by its hash). Rate limiting is done by django-axes."""
import hashlib

from django.contrib.auth.backends import ModelBackend

from .models import User, email_key


class EmailBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        try:
            user = User.objects.get(email_key=email_key(username))
        except User.DoesNotExist:
            User().set_password(password)  # same work either way, so timing does not reveal accounts
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None


def axes_username(request, credentials):
    """django-axes stores this instead of the email, so failed sign-ins never keep an email in the database."""
    raw = (credentials or {}).get('username') or ''
    return hashlib.sha256(raw.strip().lower().encode('utf-8')).hexdigest()[:32]
