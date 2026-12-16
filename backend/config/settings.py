"""
Django settings for Wait Ko Bolo NO (WKBN) backend.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from backend/.env if present
load_dotenv(BASE_DIR / '.env')


def _split_csv(value: str, default: list[str]) -> list[str]:
    items = [item.strip() for item in value.split(',') if item.strip()]
    return items or default


SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'dev-only-insecure-fallback-key-change-in-env',
)

DEBUG = os.environ.get('DJANGO_DEBUG', 'True').lower() in ('1', 'true', 'yes', 'on')

ALLOWED_HOSTS = _split_csv(
    os.environ.get('DJANGO_ALLOWED_HOSTS', ''),
    ['localhost', '127.0.0.1'],
)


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


# Database
# SQLite initially for local development

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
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
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# Static & Media files (CSS, JavaScript, Images, Uploads)

STATIC_URL = 'static/'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# CORS Configuration

CORS_ALLOWED_ORIGINS = _split_csv(
    os.environ.get('CORS_ALLOWED_ORIGINS', ''),
    [
        'http://localhost:5173',
        'http://127.0.0.1:5173',
        'http://localhost:5174',
        'http://127.0.0.1:5174',
    ],
)
CORS_ALLOW_CREDENTIALS = True
CORS_EXPOSE_HEADERS = ['Content-Disposition']

CSRF_TRUSTED_ORIGINS = _split_csv(
    os.environ.get('CSRF_TRUSTED_ORIGINS', ''),
    [
        'http://localhost:5173',
        'http://127.0.0.1:5173',
        'http://localhost:5174',
        'http://127.0.0.1:5174',
    ],
)


FRONTEND_PUBLIC_URL = os.environ.get('FRONTEND_PUBLIC_URL', '').rstrip('/')

# Notification Provider Settings (Server-side only; never expose to frontend)
WKBN_NOTIFICATION_ASYNC_WORKER = os.environ.get(
    'WKBN_NOTIFICATION_ASYNC_WORKER', 'False'
).lower() in ('1', 'true', 'yes', 'on')

WKBN_EMAIL_HOST = os.environ.get('WKBN_EMAIL_HOST', '').strip()
WKBN_EMAIL_PORT = int(os.environ.get('WKBN_EMAIL_PORT', '587') or '587')
WKBN_EMAIL_HOST_USER = os.environ.get('WKBN_EMAIL_HOST_USER', '').strip()
WKBN_EMAIL_HOST_PASSWORD = os.environ.get('WKBN_EMAIL_HOST_PASSWORD', '')
WKBN_EMAIL_USE_TLS = os.environ.get('WKBN_EMAIL_USE_TLS', 'True').lower() in (
    '1',
    'true',
    'yes',
    'on',
)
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

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'public_join': os.environ.get('WKBN_THROTTLE_PUBLIC_JOIN', '60/minute'),
        'public_track': os.environ.get('WKBN_THROTTLE_PUBLIC_TRACK', '240/minute'),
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
