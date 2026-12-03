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
    # DES-012. Listed after accounts, so templates in accounts win over allauth's.
    "allauth",
    "allauth.account",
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
    "allauth.account.middleware.AccountMiddleware",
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
                "accounts.context_processors.profile_banner",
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

LOGIN_REDIRECT_URL = "home"
LOGIN_URL = "account_login"
LOGOUT_REDIRECT_URL = "home"


# Accounts: django-allauth (DES-012). The email address is the username; the
# adapter keeps them in step. Signup is accounts.signup (email link first, then
# password); allauth's own signup is closed in the adapter.
# Turnstile keys (TURNSTILE_SITE_KEY, TURNSTILE_SECRET_KEY) are set in dev.py,
# test.py and cloud.py, not here (DES-003).

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",  # admin login by username
    "allauth.account.auth_backends.AuthenticationBackend",  # login by email
]

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]  # unused: signup is ours
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = "mandatory"  # every user is created verified anyway
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_LOGIN_ON_PASSWORD_RESET = True
ACCOUNT_LOGIN_BY_CODE_ENABLED = True
ACCOUNT_SESSION_REMEMBER = None  # show a "Remember me" checkbox
ACCOUNT_LOGOUT_ON_GET = False
ACCOUNT_EMAIL_NOTIFICATIONS = True  # e.g. "your password was changed"
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Veteran Academic Exchange] "
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https"  # dev.py overrides it to http
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
ACCOUNT_RATE_LIMITS = {
    # accounts.signup: the email form per IP is allauth's "signup" (20/m/ip);
    # emails to one address, first send and resends together:
    "signup_email": "5/h/key",
}
ACCOUNT_FORMS = {
    "reset_password": "accounts.forms.BotCheckedResetPasswordForm",
    "request_login_code": "accounts.forms.BotCheckedRequestLoginCodeForm",
}

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
