"""
Django settings for Wait Ko Bolo NO (WKBN) backend.
"""

import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from backend/.env if present
load_dotenv(BASE_DIR / '.env')


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == '':
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


def _split_csv(value: str, default: list[str]) -> list[str]:
    items = [item.strip() for item in value.split(',') if item.strip()]
    return items or default


DEBUG = _env_bool('DJANGO_DEBUG', default=True)

DEV_FALLBACK_SECRET = 'dev-only-insecure-fallback-key-change-in-env'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '').strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = DEV_FALLBACK_SECRET
    else:
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY must be set to a strong unique secret when DJANGO_DEBUG=False.'
        )
elif not DEBUG and (SECRET_KEY == DEV_FALLBACK_SECRET or len(SECRET_KEY) < 32):
    raise ImproperlyConfigured(
        'DJANGO_SECRET_KEY cannot use the development fallback or be shorter than 32 chars in production.'
    )

IS_RENDER = os.environ.get('RENDER', '').strip().lower() in ('1', 'true', 'yes', 'on')

ALLOWED_HOSTS = _split_csv(
    os.environ.get('DJANGO_ALLOWED_HOSTS', ''),
    ['localhost', '127.0.0.1'] if DEBUG else [],
)
_RENDER_HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip()
if _RENDER_HOSTNAME and _RENDER_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_RENDER_HOSTNAME)


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database configuration (DATABASE_URL -> DB_ENGINE=postgresql -> SQLite dev fallback)
_DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
if _DATABASE_URL:
    _parsed_db = urlparse(_DATABASE_URL)
    _scheme = _parsed_db.scheme.lower()
    if _scheme in ('postgres', 'postgresql'):
        _db_query = parse_qs(_parsed_db.query)
        _sslmode = (_db_query.get('sslmode') or [''])[0]
        _pg_options = {'sslmode': _sslmode} if _sslmode else {}
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.postgresql',
                'NAME': unquote(_parsed_db.path.lstrip('/')),
                'USER': unquote(_parsed_db.username or ''),
                'PASSWORD': unquote(_parsed_db.password or ''),
                'HOST': _parsed_db.hostname or 'localhost',
                'PORT': str(_parsed_db.port or 5432),
                'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60') or '60'),
                'CONN_HEALTH_CHECKS': True,
                **({'OPTIONS': _pg_options} if _pg_options else {}),
            }
        }
    elif _scheme == 'sqlite':
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': unquote(_parsed_db.path) or (BASE_DIR / 'db.sqlite3'),
                'OPTIONS': {
                    'timeout': 20,
                    'transaction_mode': 'IMMEDIATE',
                },
            }
        }
    else:
        raise ImproperlyConfigured(f'Unsupported DATABASE_URL scheme: {_scheme}')
else:
    DB_ENGINE = os.environ.get('DB_ENGINE', 'sqlite3').strip().lower()
    if DB_ENGINE in ('postgresql', 'postgres'):
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.postgresql',
                'NAME': os.environ.get('DB_NAME', 'wkbn'),
                'USER': os.environ.get('DB_USER', 'wkbn'),
                'PASSWORD': os.environ.get('DB_PASSWORD', ''),
                'HOST': os.environ.get('DB_HOST', 'localhost'),
                'PORT': os.environ.get('DB_PORT', '5432'),
                'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60') or '60'),
                'CONN_HEALTH_CHECKS': True,
            }
        }
    else:
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': Path(os.environ.get('SQLITE_DB_PATH', BASE_DIR / 'db.sqlite3')),
                'OPTIONS': {
                    'timeout': 20,
                    'transaction_mode': 'IMMEDIATE',
                },
            }
        }


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization

LANGUAGE_CODE = 'en-us'
TIME_ZONE = os.environ.get('DJANGO_TIME_ZONE', 'UTC')
USE_I18N = True
USE_TZ = True


# Static & Media files (CSS, JavaScript, Images, Uploads)

STATIC_URL = 'static/'
STATIC_ROOT = Path(os.environ.get('DJANGO_STATIC_ROOT', BASE_DIR / 'staticfiles'))
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(os.environ.get('DJANGO_MEDIA_ROOT', BASE_DIR / 'media'))
WKBN_SERVE_MEDIA_DIRECTLY = _env_bool('WKBN_SERVE_MEDIA_DIRECTLY', default=DEBUG)

# Persistent cloud object storage (S3 / Cloudflare R2 / Spaces) vs local dev filesystem
WKBN_MEDIA_STORAGE = os.environ.get('WKBN_MEDIA_STORAGE', 'local').strip().lower()
AWS_STORAGE_BUCKET_NAME = os.environ.get('AWS_STORAGE_BUCKET_NAME', '').strip()
AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY_ID', '').strip()
AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET_ACCESS_KEY', '').strip()
AWS_S3_REGION_NAME = os.environ.get('AWS_S3_REGION_NAME', '').strip() or None
AWS_S3_ENDPOINT_URL = os.environ.get('AWS_S3_ENDPOINT_URL', '').strip() or None
AWS_S3_CUSTOM_DOMAIN = os.environ.get('AWS_S3_CUSTOM_DOMAIN', '').strip() or None
AWS_QUERYSTRING_AUTH = _env_bool('AWS_QUERYSTRING_AUTH', default=False)
AWS_DEFAULT_ACL = None
AWS_S3_FILE_OVERWRITE = False
AWS_S3_OBJECT_PARAMETERS = {'CacheControl': 'max-age=86400'}

_USE_S3_STORAGE = WKBN_MEDIA_STORAGE == 's3' or (
    WKBN_MEDIA_STORAGE == 'auto' and bool(AWS_STORAGE_BUCKET_NAME)
)
if _USE_S3_STORAGE:
    if not AWS_STORAGE_BUCKET_NAME:
        raise ImproperlyConfigured(
            'AWS_STORAGE_BUCKET_NAME must be configured when WKBN_MEDIA_STORAGE=s3.'
        )
    DEFAULT_FILE_STORAGE_BACKEND = 'storages.backends.s3.S3Storage'
else:
    DEFAULT_FILE_STORAGE_BACKEND = 'django.core.files.storage.FileSystemStorage'

STORAGES = {
    'default': {
        'BACKEND': DEFAULT_FILE_STORAGE_BACKEND,
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

FILE_UPLOAD_MAX_MEMORY_SIZE = 3 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Security Headers, TLS & Cookies (automatically hardened when DJANGO_DEBUG=False)

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = _env_bool('DJANGO_SESSION_COOKIE_SECURE', default=not DEBUG)
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SECURE = _env_bool('DJANGO_CSRF_COOKIE_SECURE', default=not DEBUG)
SECURE_SSL_REDIRECT = _env_bool('DJANGO_SECURE_SSL_REDIRECT', default=not DEBUG)
SECURE_REDIRECT_EXEMPT = [r'^api/health/?$']
SECURE_HSTS_SECONDS = int(
    os.environ.get('DJANGO_SECURE_HSTS_SECONDS', '31536000' if not DEBUG else '0') or '0'
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool(
    'DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS', default=not DEBUG
)
SECURE_HSTS_PRELOAD = _env_bool('DJANGO_SECURE_HSTS_PRELOAD', default=False)

if _env_bool('DJANGO_USE_PROXY_HEADERS', default=IS_RENDER):
    USE_X_FORWARDED_HOST = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


# CORS & CSRF Origins

_DEV_ORIGINS = [
    'http://localhost:5173',
    'http://127.0.0.1:5173',
    'http://localhost:5174',
    'http://127.0.0.1:5174',
]
CORS_ALLOWED_ORIGINS = _split_csv(
    os.environ.get('CORS_ALLOWED_ORIGINS', ''),
    _DEV_ORIGINS if DEBUG else [],
)
CORS_ALLOW_CREDENTIALS = True
CORS_EXPOSE_HEADERS = ['Content-Disposition']

CSRF_TRUSTED_ORIGINS = _split_csv(
    os.environ.get('CSRF_TRUSTED_ORIGINS', ''),
    _DEV_ORIGINS if DEBUG else [],
)

FRONTEND_PUBLIC_URL = os.environ.get('FRONTEND_PUBLIC_URL', '').rstrip('/')


# Notification Provider Settings (Server-side only; never expose to frontend)

WKBN_NOTIFICATION_ASYNC_WORKER = _env_bool('WKBN_NOTIFICATION_ASYNC_WORKER', default=False)

WKBN_EMAIL_HOST = os.environ.get('WKBN_EMAIL_HOST', '').strip()
WKBN_EMAIL_PORT = int(os.environ.get('WKBN_EMAIL_PORT', '587') or '587')
WKBN_EMAIL_HOST_USER = os.environ.get('WKBN_EMAIL_HOST_USER', '').strip()
WKBN_EMAIL_HOST_PASSWORD = os.environ.get('WKBN_EMAIL_HOST_PASSWORD', '')
WKBN_EMAIL_USE_TLS = _env_bool('WKBN_EMAIL_USE_TLS', default=True)
WKBN_EMAIL_FROM = os.environ.get(
    'WKBN_EMAIL_FROM', 'Wait Ko Bolo NO <no-reply@wkbn.local>'
).strip()

WKBN_SMS_PROVIDER = os.environ.get('WKBN_SMS_PROVIDER', '').strip().lower()
WKBN_SMS_API_URL = os.environ.get('WKBN_SMS_API_URL', '').strip()
WKBN_SMS_API_KEY = os.environ.get('WKBN_SMS_API_KEY', '').strip()
WKBN_SMS_FROM_NUMBER = os.environ.get('WKBN_SMS_FROM_NUMBER', '').strip()
WKBN_TWILIO_ACCOUNT_SID = os.environ.get('WKBN_TWILIO_ACCOUNT_SID', '').strip()
WKBN_TWILIO_AUTH_TOKEN = os.environ.get('WKBN_TWILIO_AUTH_TOKEN', '').strip()


# Django REST Framework Configuration

_NUM_PROXIES = os.environ.get('DRF_NUM_PROXIES', '1' if IS_RENDER else '').strip()

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'EXCEPTION_HANDLER': 'core.exceptions.wkbn_exception_handler',
    'DEFAULT_THROTTLE_RATES': {
        'auth_register': os.environ.get('WKBN_THROTTLE_AUTH_REGISTER', '10/minute'),
        'auth_login': os.environ.get('WKBN_THROTTLE_AUTH_LOGIN', '15/minute'),
        'public_join': os.environ.get('WKBN_THROTTLE_PUBLIC_JOIN', '60/minute'),
        'public_track': os.environ.get('WKBN_THROTTLE_PUBLIC_TRACK', '240/minute'),
        'public_preferences': os.environ.get('WKBN_THROTTLE_PUBLIC_PREFS', '30/minute'),
        'notification_retry': os.environ.get('WKBN_THROTTLE_NOTIF_RETRY', '30/minute'),
        'sensitive_write': os.environ.get('WKBN_THROTTLE_SENSITIVE_WRITE', '120/minute'),
    },
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
        *(
            ['rest_framework.renderers.BrowsableAPIRenderer']
            if DEBUG
            else []
        ),
    ],
}
if _NUM_PROXIES.isdigit():
    REST_FRAMEWORK['NUM_PROXIES'] = int(_NUM_PROXIES)


# Structured Application & Security Logging

LOG_LEVEL = os.environ.get('DJANGO_LOG_LEVEL', 'INFO').upper()

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'wkbn_structured': {
            'format': '[%(asctime)s] %(levelname)s %(name)s: %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'wkbn_structured',
        },
    },
    'loggers': {
        'django.security': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'core': {
            'handlers': ['console'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
    },
}
