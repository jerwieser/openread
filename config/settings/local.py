"""Local development: debug on, mail printed to the console."""

from .base import *  # noqa: F403
from .base import CSRF_TRUSTED_ORIGINS

DEBUG = True

if not CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS = [  # noqa: F811
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]
