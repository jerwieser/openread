"""Shared settings.

Environment variables are the source of truth (12-factor). When `envs/.env.local`
exists it fills in anything not already set, and never overrides the process
environment. Production does not ship that file.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env(
    ENVIRONMENT=(str, "local"),
    IMAGE_TAG=(str, "dev"),
    POSTGRES_PORT=(int, 5432),
    POSTGRES_SSLMODE=(str, ""),
)

_env_file = BASE_DIR / "envs" / ".env.local"
if _env_file.exists():
    env.read_env(_env_file)

ENVIRONMENT = env("ENVIRONMENT")
SECRET_KEY = env("SECRET_KEY")
IMAGE_TAG = env("IMAGE_TAG")

DEBUG = False

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "web"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.postgres",
    "allauth",
    "allauth.account",
    "django_htmx",
    "common",
    "accounts",
    "catalogue",
    "bookshelf",
    "tracks",
    "reflections",
    "messaging",
    "suggestions",
    "pages",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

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
                "common.context.navigation",
            ],
        },
    },
]

_sslmode = env("POSTGRES_SSLMODE") or ("require" if ENVIRONMENT == "production" else "")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB"),
        "USER": env("POSTGRES_USER"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST", default="localhost"),
        "PORT": env("POSTGRES_PORT"),
        "OPTIONS": {"sslmode": _sslmode} if _sslmode else {},
        "CONN_MAX_AGE": env.int("CONN_MAX_AGE", default=0),
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SITE_ID = 1
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
ACCOUNT_SIGNUP_FORM_CLASS = "accounts.signup.SignupExtraForm"
ACCOUNT_FORMS = {
    "login": "accounts.forms.OpenReadLoginForm",
    "signup": "accounts.forms.OpenReadSignupForm",
    "reset_password": "accounts.forms.OpenReadResetPasswordForm",
    "reset_password_from_key": "accounts.forms.OpenReadResetPasswordKeyForm",
    "change_password": "accounts.forms.OpenReadChangePasswordForm",
}
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_EMAIL_SUBJECT_PREFIX = ""
ACCOUNT_SESSION_REMEMBER = None
ACCOUNT_DEFAULT_HTTP_PROTOCOL = "https" if ENVIRONMENT == "production" else "http"
LOGIN_REDIRECT_URL = "discover"
ACCOUNT_LOGOUT_REDIRECT_URL = "home"
LOGIN_URL = "account_login"

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

AZURE_STORAGE_CONNECTION_STRING = env("AZURE_STORAGE_CONNECTION_STRING", default="")
AZURE_STORAGE_CONTAINER = env("AZURE_STORAGE_CONTAINER_MEDIA", default="media")
AZURE_STORAGE_CONTAINER_STATIC = env("AZURE_STORAGE_CONTAINER_STATIC", default="")
if AZURE_STORAGE_CONNECTION_STRING:
    STORAGES["default"] = {"BACKEND": "common.storage.AzureBlobStorage"}

AZURE_COMMUNICATION_CONNECTION_STRING = env("AZURE_COMMUNICATION_CONNECTION_STRING", default="")
DEFAULT_FROM_EMAIL = env("EMAIL_FROM", default="noreply@localhost")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
if ENVIRONMENT == "production" and AZURE_COMMUNICATION_CONNECTION_STRING:
    _mail_backend = "common.mail.AzureCommunicationEmailBackend"
else:
    _mail_backend = "django.core.mail.backends.console.EmailBackend"
MAILERS = {"default": {"BACKEND": _mail_backend}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {
        "handlers": ["console"],
        "level": env("LOG_LEVEL", default="INFO").upper(),
    },
    "loggers": {
        # The Azure SDK logs every blob request at INFO, which buries collectstatic.
        "azure": {"level": "WARNING"},
    },
}
