"""Language codes readers and catalogue rows share.

Codes are BCP 47-ish and lowercase: "en", "pt-br". The interface itself is
English; these codes choose a book's title and an author's name.
"""

import re

LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}(-[a-z0-9]{2,8})*$")


def main_language(code: str) -> str:
    """Return a tag's main language: "nl" for "nl-be", "ru" for "ru-petr1708"."""
    return code.strip().lower().split("-", 1)[0]


NAMES = {
    "ar": "Arabic",
    "cs": "Czech",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "fi": "Finnish",
    "fr": "French",
    "he": "Hebrew",
    "hi": "Hindi",
    "hu": "Hungarian",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "la": "Latin",
    "nl": "Dutch",
    "no": "Norwegian",
    "pl": "Polish",
    "pt": "Portuguese",
    "pt-br": "Brazilian Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sv": "Swedish",
    "tr": "Turkish",
    "zh": "Chinese",
}


def language_name(code: str) -> str:
    return NAMES.get(code.lower(), code)


def clean_language_list(value: str, *, limit: int = 10) -> list[str]:
    """Split a comma-separated list of language codes."""
    from django.core.exceptions import ValidationError

    codes: list[str] = []
    for part in value.split(","):
        code = part.strip().lower().replace("_", "-")
        if not code:
            continue
        if not LANGUAGE_CODE.fullmatch(code):
            raise ValidationError(f"{part.strip()!r} is not a language code like en or pt-br.")
        if code not in codes:
            codes.append(code)
    if len(codes) > limit:
        raise ValidationError(f"Choose at most {limit}.")
    return codes


def reading_languages(request) -> list[str]:
    """Languages to show titles in: the reader's list, or the browser's."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.reading_languages:
        return list(user.reading_languages)
    chosen: list[str] = []
    header = request.headers.get("Accept-Language", "en")
    for part in header.split(","):
        tag = part.split(";", 1)[0].strip().lower().replace("_", "-")
        primary = tag.split("-", 1)[0]
        code = tag if tag in NAMES else primary
        if LANGUAGE_CODE.fullmatch(code) and code not in chosen:
            chosen.append(code)
        if len(chosen) == 3:
            break
    return chosen or ["en"]
