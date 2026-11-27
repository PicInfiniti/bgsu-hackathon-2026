"""Django settings for Falcon Follow-up.

Secrets come from backend/.env (never committed): DJANGO_SECRET_KEY, DATA_ENCRYPTION_KEY, AIVANA_API_KEY, DEMO_LOGIN.
SQLite now; set DATABASE_URL (e.g. postgres://user:pass@host/db) to use PostgreSQL.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent          # backend_django/
REPO_DIR = BASE_DIR.parent                                 # the repository root
sys.path.insert(0, str(REPO_DIR))                          # reuse the tested pure-Python modules in backend/
load_dotenv(os.environ.get('COACH_ENV_FILE', REPO_DIR / 'backend' / '.env'), override=False)

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or ('test-only-not-secret' if os.environ.get('FALCON_TESTING') else None)
if not SECRET_KEY:
    raise RuntimeError('Set DJANGO_SECRET_KEY in backend/.env')
DEBUG = os.environ.get('DJANGO_DEBUG') == '1'
ALLOWED_HOSTS = ['127.0.0.1', 'localhost', 'testserver']

INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'channels',
    'axes',
    'accounts',
    'features',
    'chat',
    'roster',
    'schedule',
    'meetings',
    'notes',
    'film',
    'boards',
    'ai',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'accounts.middleware.ApiAccessMiddleware',
    'accounts.middleware.AppStateMiddleware',
    'accounts.middleware.PrivacyHeadersMiddleware',
    'axes.middleware.AxesMiddleware',
]

ROOT_URLCONF = 'falcon.urls'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates', 'DIRS': [], 'APP_DIRS': True,
    'OPTIONS': {'context_processors': ['django.template.context_processors.request', 'django.contrib.auth.context_processors.auth',
                                       'django.contrib.messages.context_processors.messages']},
}]
WSGI_APPLICATION = 'falcon.wsgi.application'
ASGI_APPLICATION = 'falcon.asgi.application'
CHANNEL_LAYERS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}  # Redis later, for several servers

DATABASES = {'default': dj_database_url.config(default=f"sqlite:///{BASE_DIR / 'falcon.sqlite3'}", conn_max_age=60)}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'accounts.User'

PASSWORD_HASHERS = ['django.contrib.auth.hashers.Argon2PasswordHasher', 'django.contrib.auth.hashers.ScryptPasswordHasher',
                    'accounts.hashers.FastApiScryptHasher']  # reads passwords imported from the FastAPI version
AUTH_PASSWORD_VALIDATORS = [{'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}}]
AUTHENTICATION_BACKENDS = ['axes.backends.AxesStandaloneBackend', 'accounts.backends.EmailBackend']

# Sign-in limit: 5 failed tries for one email or one address, then a 15-minute block.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = ['username', 'ip_address']
AXES_USERNAME_CALLABLE = 'accounts.backends.axes_username'      # stores a hash, never the email
AXES_LOCKOUT_CALLABLE = 'accounts.views.locked_out'
AXES_RESET_ON_SUCCESS = True
AXES_VERBOSE = False

# Cookies and headers
SESSION_COOKIE_NAME = 'ff_session'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Strict'
SESSION_COOKIE_AGE = 12 * 3600
SESSION_COOKIE_SECURE = os.environ.get('COOKIE_SECURE') == '1'
# When hosted over HTTPS (COOKIE_SECURE=1): secure cookies, redirect to HTTPS, and HSTS.
if SESSION_COOKIE_SECURE:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
CSRF_COOKIE_SAMESITE = 'Strict'
CSRF_COOKIE_HTTPONLY = False          # the page reads it and sends it back as X-CSRFToken
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
CSRF_TRUSTED_ORIGINS = ['http://127.0.0.1:5175', 'http://localhost:5175']
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'no-referrer'
X_FRAME_OPTIONS = 'DENY'
# No CORS headers are sent: the browser only reaches the API through the app's own address (Vite proxy).

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['accounts.permissions.CsrfSessionAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_RENDERER_CLASSES': ['rest_framework.renderers.JSONRenderer'],
    'UNAUTHENTICATED_USER': None,
    'EXCEPTION_HANDLER': 'accounts.permissions.exception_handler',
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = False
USE_TZ = True
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Messages and secrets never go to the logs.
LOGGING = {'version': 1, 'disable_existing_loggers': False, 'handlers': {'console': {'class': 'logging.StreamHandler'}},
           'loggers': {'django.request': {'handlers': ['console'], 'level': 'ERROR'}, 'axes': {'handlers': ['console'], 'level': 'WARNING'}}}

TEAM_ID = 'falcons'
FILM_DIR = os.environ.get('COACH_FILM_DIR') or str(REPO_DIR / 'data' / 'film')   # uploaded game film and drawings (git-ignored)
NOTE_FILES_DIR = os.environ.get('NOTE_FILES_DIR') or str(BASE_DIR / 'falcon_files')   # note photos and pen drawings (git-ignored)
DEMO_PASSWORD = 'Falcons-Demo-2026'     # synthetic demo accounts only (see README → Demo accounts)

# JSON bodies such as ICA recordings (base64) and photos can be large; film uploads are streamed.
DATA_UPLOAD_MAX_MEMORY_SIZE = 45 * 1024 * 1024
