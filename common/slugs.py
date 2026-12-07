"""Slugs shared by the catalogue, tracks and reflections."""

import re
import secrets

from django.utils.text import slugify as django_slugify

RESERVED_HANDLES = frozenset({"openread", "admin", "accounts", "account"})
HANDLE_MAX = 60


def slugify(value: str) -> str:
    """ASCII slug. "Père Goriot" becomes "pere-goriot"."""
    return django_slugify(value, allow_unicode=False)


def unique_slug(model, value: str, *, max_length: int = 120) -> str:
    """A slug that is not already taken on `model`."""
    base = slugify(value)[:max_length].strip("-") or "item"
    candidate = base
    number = 2
    while model.objects.filter(slug=candidate).exists():
        suffix = f"-{number}"
        candidate = f"{base[: max_length - len(suffix)].strip('-')}{suffix}"
        number += 1
        if number > 500:
            token = secrets.token_hex(2)
            candidate = f"{base[: max_length - 5].strip('-')}-{token}"
            break
    return candidate


def unique_handle(value: str) -> str:
    """A reader's public handle, unique and not one of the reserved words."""
    from accounts.models import User

    base = slugify(value)[: HANDLE_MAX - 4].strip("-") or "reader"
    if base in RESERVED_HANDLES:
        base = f"{base}-reader"
    candidate = base[:HANDLE_MAX]
    number = 2
    while User.objects.filter(handle=candidate).exists():
        suffix = f"-{number}"
        candidate = f"{base[: HANDLE_MAX - len(suffix)].strip('-')}{suffix}"
        number += 1
    return candidate


def escape_like(value: str) -> str:
    """Escape a value for a LIKE pattern that uses backslash as the escape."""
    return re.sub(r"([\\%_])", r"\\\1", value)
