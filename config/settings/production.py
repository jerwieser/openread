"""Production. TLS is terminated in front of the app (Azure App Service)."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import (  # noqa: F401
    ALLOWED_HOSTS,
    AZURE_COMMUNICATION_CONNECTION_STRING,
    CSRF_TRUSTED_ORIGINS,
    DATABASES,
    DEFAULT_FROM_EMAIL,
    ENVIRONMENT,
    SECRET_KEY,
    env,
)

DEBUG = False

if ENVIRONMENT != "production":
    raise ImproperlyConfigured("Production settings require ENVIRONMENT=production.")

_hostname = env("WEBSITE_HOSTNAME", default="")
if _hostname and _hostname not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_hostname)
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set ALLOWED_HOSTS.")

_origin = f"https://{_hostname}" if _hostname else ""
if _origin and _origin not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(_origin)

if SECRET_KEY.startswith("change-me") or SECRET_KEY.startswith("local-dev") or len(SECRET_KEY) < 32:
    raise ImproperlyConfigured("Set SECRET_KEY to a long random value.")

_missing = [
    name
    for name, value in (
        ("AZURE_COMMUNICATION_CONNECTION_STRING", AZURE_COMMUNICATION_CONNECTION_STRING),
        ("EMAIL_FROM", DEFAULT_FROM_EMAIL if DEFAULT_FROM_EMAIL != "noreply@localhost" else ""),
        ("AZURE_STORAGE_CONNECTION_STRING", env("AZURE_STORAGE_CONNECTION_STRING", default="")),
    )
    if not value
]
if _missing:
    raise ImproperlyConfigured(f"Set {', '.join(_missing)} in production.")

# Static files live in the Azure static container when it is configured (the
# laptop collectstatic script and the container start both upload there).
# Otherwise WhiteNoise serves what collectstatic wrote into the image.
if env("AZURE_STORAGE_CONNECTION_STRING", default="") and env("AZURE_STORAGE_CONTAINER_STATIC", default=""):
    STORAGES["staticfiles"] = {"BACKEND": "common.storage.AzureStaticStorage"}  # noqa: F405
else:
    STORAGES["staticfiles"] = {  # noqa: F405
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    }

# A partial swap was paying to open a new database connection every time.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("CONN_MAX_AGE", default=60)

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# The platform talks HTTP to the container and sets X-Forwarded-Proto. Redirect
# only when that header says the browser used HTTP, which SecurityMiddleware does
# once SECURE_PROXY_SSL_HEADER is set. Health checks hit the public https URL.
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REFERRER_POLICY = "same-origin"
