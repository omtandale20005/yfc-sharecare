"""
Production Django settings for YFC ShareCare (Phase 3).

Usage:
    export DJANGO_SETTINGS_MODULE=config.settings_prod
    export DJANGO_SECRET_KEY="<strong-random-key>"
    export DJANGO_ALLOWED_HOSTS="yourdomain.org,www.yourdomain.org"
"""

import os
from urllib.parse import unquote, urlparse
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401, F403

DEBUG = False

# Ensure logs directory exists on fresh cloud containers
(BASE_DIR / 'logs').mkdir(parents=True, exist_ok=True)

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '').strip()
if not SECRET_KEY or SECRET_KEY.startswith('django-insecure-'):
    raise ImproperlyConfigured('Set a strong, non-default DJANGO_SECRET_KEY in production.')

# Support explicit DJANGO_ALLOWED_HOSTS plus Render/Railway platform hostname env vars
_allowed_hosts = [
    h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', '').split(',') if h.strip()
]
for _platform_host_var in ('RENDER_EXTERNAL_HOSTNAME', 'RAILWAY_PUBLIC_DOMAIN'):
    _ph = os.environ.get(_platform_host_var, '').strip()
    if _ph and _ph not in _allowed_hosts:
        _allowed_hosts.append(_ph)

ALLOWED_HOSTS = _allowed_hosts
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured('Set DJANGO_ALLOWED_HOSTS in production.')

_csrf_origins = [
    origin.strip() for origin in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if origin.strip()
]
for _platform_host_var in ('RENDER_EXTERNAL_HOSTNAME', 'RAILWAY_PUBLIC_DOMAIN'):
    _ph = os.environ.get(_platform_host_var, '').strip()
    if _ph:
        _origin = f'https://{_ph}'
        if _origin not in _csrf_origins:
            _csrf_origins.append(_origin)
CSRF_TRUSTED_ORIGINS = _csrf_origins

# PostgreSQL database configuration (supports DATABASE_URL on Render/Railway or separate DB_* vars)
_database_url = os.environ.get('DATABASE_URL', '').strip()
if _database_url:
    _parsed = urlparse(_database_url)
    _scheme = _parsed.scheme.lower()
    if _scheme in ('postgres', 'postgresql', 'pgsql'):
        _engine = 'django.db.backends.postgresql'
        _default_port = '5432'
    else:
        _engine = os.environ.get('DB_ENGINE', 'django.db.backends.sqlite3')
        _default_port = ''
    DATABASES = {
        'default': {
            'ENGINE': _engine,
            'NAME': unquote(_parsed.path.lstrip('/')),
            'USER': unquote(_parsed.username or ''),
            'PASSWORD': unquote(_parsed.password or ''),
            'HOST': _parsed.hostname or '',
            'PORT': str(_parsed.port or _default_port),
            'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': os.environ.get('DB_ENGINE', 'django.db.backends.postgresql'),
            'NAME': os.environ.get('DB_NAME', 'yfc_sharecare'),
            'USER': os.environ.get('DB_USER', ''),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
            'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        }
    }

# Static file serving via WhiteNoise
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    *MIDDLEWARE[1:],
]
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# HTTPS & Secure Cookies
SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1', 'yes')
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '31536000'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_REFERRER_POLICY = 'same-origin'

# SMTP Email Backend (when enabled)
if EMAIL_NOTIFICATIONS_ENABLED:
    EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')

# Production rotating error log + console
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '[{asctime}] {levelname} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
        'error_file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': BASE_DIR / 'logs' / 'yfc_errors.log',
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 5,
            'formatter': 'standard',
            'level': 'ERROR',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['console', 'error_file'],
            'level': 'WARNING',
            'propagate': False,
        },
        'yfc_sharecare': {
            'handlers': ['console', 'error_file'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}
