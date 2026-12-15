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

_TESTING = bool(os.environ.get('FALCON_TESTING')) or 'pytest' in sys.modules   # the test run (pytest loads settings first)
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or ('test-only-not-secret' if _TESTING else None)
if not SECRET_KEY:
    raise RuntimeError('Set DJANGO_SECRET_KEY in backend/.env')
DEBUG = os.environ.get('DJANGO_DEBUG') == '1'
_env_list = lambda name: [v.strip() for v in os.environ.get(name, '').split(',') if v.strip()]  # noqa: E731
# Hosted: ALLOWED_HOSTS=my-app.onrender.com (comma separated). Render also sets RENDER_EXTERNAL_HOSTNAME.
ALLOWED_HOSTS = ['127.0.0.1', 'localhost', 'testserver', *_env_list('ALLOWED_HOSTS')]
if os.environ.get('RENDER_EXTERNAL_HOSTNAME'):
    ALLOWED_HOSTS.append(os.environ['RENDER_EXTERNAL_HOSTNAME'])

# DEMO_MODE=1: the public online demo. Only made-up data (seeded fresh at every start and every night), demo
# buttons instead of passwords, Private mode forced on (no AI calls, no key), no uploads/deleting/invites/account
# changes, and no calls. See accounts/demo.py and DEPLOY.md.
DEMO_MODE = os.environ.get('DEMO_MODE') == '1'
# Hard AI limits set by whoever runs the server (environment only: nobody can change them from the app).
# They protect a $0 budget: when a limit is reached, AI features pause and the rest of the app keeps working.
#   AI_HARD_LIMIT_TOKENS: all Aivana tokens this server may ever use (as counted in its own database).
#   AI_DAILY_LIMIT_TOKENS: tokens per UTC day.
# The online demo makes no AI calls at all unless DEMO_AI_ALLOWED=1 AND both limits are set.
AI_HARD_LIMIT_TOKENS = int(os.environ['AI_HARD_LIMIT_TOKENS']) if os.environ.get('AI_HARD_LIMIT_TOKENS') else None
AI_DAILY_LIMIT_TOKENS = int(os.environ['AI_DAILY_LIMIT_TOKENS']) if os.environ.get('AI_DAILY_LIMIT_TOKENS') else None
DEMO_AI_ALLOWED = os.environ.get('DEMO_AI_ALLOWED') == '1'
# Online demo: every visitor gets a private copy of the made-up team (accounts/sandbox.py). SQLite only.
DEMO_SANDBOXES = os.environ.get('DEMO_SANDBOXES', '1') == '1'
DEMO_SANDBOX_DIR = os.environ.get('DEMO_SANDBOX_DIR') or str(BASE_DIR / 'demo-sandboxes')
DEMO_SANDBOX_MAX = int(os.environ.get('DEMO_SANDBOX_MAX', '40'))              # about 0.7 MB each
DEMO_SANDBOX_IDLE_MINUTES = int(os.environ.get('DEMO_SANDBOX_IDLE_MINUTES', '120'))
DEMO_RESET_HOUR_UTC = int(os.environ.get('DEMO_RESET_HOUR_UTC', '8'))   # 08:00 UTC = 3 am US Eastern
# The built page (npm run build) served by Django from the same address, so the app needs only one server.
FRONTEND_DIST = Path(os.environ.get('FRONTEND_DIST') or (REPO_DIR / 'frontend' / 'dist'))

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
    'falcon.health.HealthzMiddleware',          # /healthz for the host's health check (before the host/HTTPS checks)
    'accounts.sandbox.SandboxMiddleware',       # online demo only: each visitor's own copy (before sessions)
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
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
    'accounts.demo.DemoGuardMiddleware',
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
CSRF_TRUSTED_ORIGINS = ['http://127.0.0.1:5175', 'http://localhost:5175', 'http://127.0.0.1:8002', 'http://localhost:8002',
                        *_env_list('CSRF_TRUSTED_ORIGINS')]
if os.environ.get('RENDER_EXTERNAL_HOSTNAME'):
    CSRF_TRUSTED_ORIGINS.append(f"https://{os.environ['RENDER_EXTERNAL_HOSTNAME']}")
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
STORAGES = {'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
            'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'}}
# WhiteNoise serves the built page's files (/assets/..., icons) from the site root.
WHITENOISE_ROOT = FRONTEND_DIST if FRONTEND_DIST.is_dir() else None
WHITENOISE_MAX_AGE = 3600


def _long_cache_for_speaker_models(headers, path, url):
    """The speaker-grouping models never change under the same name: browsers keep them for 30 days, so a returning
    visitor does not download them again (and the free plan's bandwidth is spared). The manifest stays short."""
    if url.startswith('/speaker-models/') and not url.endswith('manifest.json'):
        headers['Cache-Control'] = 'public, max-age=2592000, immutable'


WHITENOISE_ADD_HEADERS_FUNCTION = _long_cache_for_speaker_models

# Messages and secrets never go to the logs.
LOGGING = {'version': 1, 'disable_existing_loggers': False, 'handlers': {'console': {'class': 'logging.StreamHandler'}},
           'loggers': {'django.request': {'handlers': ['console'], 'level': 'ERROR'}, 'axes': {'handlers': ['console'], 'level': 'WARNING'}}}

TEAM_ID = 'falcons'
FILM_DIR = os.environ.get('COACH_FILM_DIR') or str(REPO_DIR / 'data' / 'film')   # uploaded game film and drawings (git-ignored)
NOTE_FILES_DIR = os.environ.get('NOTE_FILES_DIR') or str(BASE_DIR / 'falcon_files')   # note photos and pen drawings (git-ignored)
DEMO_PASSWORD = 'Falcons-Demo-2026'     # synthetic demo accounts only (see README → Demo accounts)

# JSON bodies such as ICA recordings (base64) and photos can be large; film uploads are streamed.
DATA_UPLOAD_MAX_MEMORY_SIZE = 45 * 1024 * 1024
