"""
Shared Django settings for every hl_vae environment.

This module is never used directly. Point DJANGO_SETTINGS_MODULE at one of the
environment modules, which import everything from here and add their own values:

- hl_vae.settings.dev    local development (manage.py's default)
- hl_vae.settings.test   pytest and CI
- hl_vae.settings.stage  stage on Cloud Run (imports cloud.py, DES-008)
- hl_vae.settings.build  `collectstatic` during `docker build` only
- hl_vae.settings.prod   prod (placeholder until a prod environment is designed)

Defaults here are the safe ones: no SECRET_KEY, no DATABASES, DEBUG off and no
allowed hosts. Each environment opts into anything less safe.

See https://docs.djangoproject.com/en/5.2/ref/settings/
"""

from pathlib import Path

import environ

# Build paths inside the project like this: BASE_DIR / 'subdir'.
# hl_vae/settings/base.py -> repo root.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# The one environment reader (DES-003). Every settings module reads config
# through `env(...)`, `env.bool(...)`, `env.list(...)` and so on, never
# os.environ directly. Settings modules are the only code that reads the
# environment; app code reads django.conf.settings. base.py reads nothing.
env = environ.Env()


# SECRET_KEY is deliberately not set: each environment module must provide one.

DEBUG = False

ALLOWED_HOSTS = []


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",  # must come before staticfiles (DES-006)
    "django.contrib.staticfiles",
    "works.apps.WorksConfig",
    "accounts.apps.AccountsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # directly after Security (DES-006)
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "hl_vae.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "hl_vae.wsgi.application"


# DATABASES is deliberately not set: each environment module chooses one.

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",  # noqa: E501
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, images). Served by WhiteNoise in every
# environment; see DES-006. Don't override these per environment.
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

LOGIN_REDIRECT_URL = 'home'
LOGIN_URL = 'accounts:login'
LOGOUT_REDIRECT_URL = 'home'

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
