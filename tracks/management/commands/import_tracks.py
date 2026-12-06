"""Copy five tracks from openread.cloud, with the same covers and books.

python manage.py import_tracks
"""

import json
import time
import urllib.parse
import urllib.request
from io import BytesIO

from django.core.management.base import BaseCommand
from PIL import Image, UnidentifiedImageError

from catalogue.clients.openlibrary import USER_AGENT
from tracks.public import TRACKS, store_catalogue

API = "https://api.openread.cloud"
PAUSE = 0.15


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _json(url: str):
    time.sleep(PAUSE)
    return json.loads(_get(url))


def _picture(url: str) -> tuple[bytes, str] | None:
    if not url:
        return None
    data = _get(url)
    if url.lower().split("?", 1)[0].endswith(".svg") or data.lstrip().startswith(b"<svg"):
        return data, "svg"
    if len(data) > 5 * 1024 * 1024:
        return None
    try:
        image = Image.open(BytesIO(data))
        kind = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}.get(image.format or "")
    except (UnidentifiedImageError, OSError):
        return None
    return (data, kind) if kind else None


class Command(BaseCommand):
    help = "Copy five tracks from openread.cloud, including their covers and any books we don't have yet."

    def handle(self, *args, **options):
        listed = _json(f"{API}/tracks")
        by_id = {row["id"]: row for row in listed}
        tracks = [by_id[slug] for slug in TRACKS if slug in by_id and not by_id[slug].get("retired")]
        slugs = list(dict.fromkeys(row["slug"] for track in tracks for row in track.get("works") or []))
        self.stdout.write(f"Fetching {len(slugs)} books for {len(tracks)} tracks…")
        found = _json(f"{API}/works?slugs={','.join(slugs)}")
        books = {row["slug"]: row for row in found}
        extras: dict[str, dict] = {}
        for index, slug in enumerate(slugs, start=1):
            data = books.get(slug)
            if data is None:
                self.stdout.write(f"[{index}/{len(slugs)}] {slug}: not on openread.cloud")
                continue
            language = data.get("language") or "en"
            expressions = _json(f"{API}/works/{slug}/expressions")
            editions = _json(f"{API}/works/{slug}/editions?language={urllib.parse.quote(language)}&limit=1")
            cover = _picture(data.get("cover") or "")
            extras[slug] = {
                "expressions": expressions,
                "edition": editions[0] if editions else None,
                "cover": cover,
            }
            self.stdout.write(f"[{index}/{len(slugs)}] {slug}")
        covers = {}
        for track in tracks:
            picture = _picture(track.get("image") or "")
            if picture:
                covers[track["id"]] = picture
        saved = store_catalogue(tracks, books, extras, covers)
        self.stdout.write(self.style.SUCCESS(f"Stored {len(saved)} tracks and {len(books)} books."))
