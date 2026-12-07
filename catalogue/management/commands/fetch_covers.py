"""Find a cover for each book that does not have one, and keep the file locally.

Open Library is searched by title and author. A book with no cover there is looked up on Wikidata,
which points at a picture on Wikimedia Commons. One request a second. The picture is saved on an
edition of that book, under media/book_covers/.

    python manage.py fetch_covers
    python manage.py fetch_covers --limit 5
    python manage.py fetch_covers --slug pride-and-prejudice
"""

import json
import time
import urllib.parse
import urllib.request
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, UnidentifiedImageError

from catalogue.clients.openlibrary import Unavailable
from catalogue.clients.wikidata import cover_url
from catalogue.models import Edition, Expression, Work

USER_AGENT = "OpenRead/1.0 (+https://github.com/jerwieser/openread)"
SEARCH = "https://openlibrary.org/search.json"
COVERS = "https://covers.openlibrary.org/b/id"
PAUSE = 1.0


def _get(url: str, params: dict | None = None, timeout: float = 20, accept: str = "application/json") -> bytes:
    full = url + (f"?{urllib.parse.urlencode(params)}" if params else "")
    request = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _search(title: str, author: str) -> list[dict]:
    payload = _get(
        SEARCH,
        {"title": title, "author": author, "fields": "title,cover_i,edition_count,first_publish_year", "limit": 10},
    )
    return json.loads(payload).get("docs", [])


def _choose(docs: list[dict], title: str, year: int | None) -> dict | None:
    titled = [doc for doc in docs if doc.get("cover_i") and str(doc.get("title", "")).casefold() == title.casefold()]
    pool = titled or [doc for doc in docs if doc.get("cover_i")]
    if not pool:
        return None

    def rank(doc: dict) -> tuple[int, int]:
        published = doc.get("first_publish_year") or year or 0
        distance = abs(published - year) if year else 0
        return (distance, -(doc.get("edition_count") or 0))

    pool.sort(key=rank)
    return pool[0]


def _picture(url: str) -> tuple[bytes, str] | None:
    data = _get(url, timeout=30, accept="image/*,*/*")
    if len(data) > 5 * 1024 * 1024:
        return None
    try:
        image = Image.open(BytesIO(data))
        kind = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}.get(image.format or "")
    except (UnidentifiedImageError, OSError):
        return None
    return (data, kind) if kind else None


def _expression(work: Work) -> Expression | None:
    rows = list(work.expressions.all())
    return (
        next((row for row in rows if row.is_original and row.title), None)
        or next((row for row in rows if row.language == "en" and row.title), None)
        or next((row for row in rows if row.title), None)
    )


class Command(BaseCommand):
    help = "Download a cover for each book that does not have one yet."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, help="Only the first N books that still need a cover.")
        parser.add_argument("--slug", help="Only this book.")

    def handle(self, *args, **options):
        queryset = (
            Work.objects.exclude(expressions__editions__cover__gt="")
            .prefetch_related("expressions__editions", "work_authors__author")
            .order_by("slug")
            .distinct()
        )
        if options["slug"]:
            queryset = queryset.filter(slug=options["slug"])
        works = list(queryset[: options["limit"]] if options["limit"] else queryset)
        if not works:
            self.stdout.write("Every book already has a cover.")
            return
        self.stdout.write(f"Looking for covers for {len(works)} books…")
        kept = 0
        for index, work in enumerate(works, start=1):
            expression = _expression(work)
            author = next((link.author.name for link in work.work_authors.all()), "")
            label = f"[{index}/{len(works)}] {work.slug}"
            if expression is None or not author:
                self.stdout.write(f"{label}: no title or author to search with")
                continue
            url = None
            fetched = None
            source = "Open Library"
            try:
                chosen = _choose(_search(expression.title, author), expression.title, work.year)
                url = f"{COVERS}/{chosen['cover_i']}-L.jpg" if chosen else None
                fetched = _picture(url) if url else None
            except (OSError, json.JSONDecodeError, KeyError, Unavailable) as error:
                self.stdout.write(f"{label}: Open Library failed ({error})")
            if fetched is None:
                self.stdout.write(f"{label}: no cover on Open Library")
                time.sleep(PAUSE)
                source = "Wikidata"
                try:
                    url = cover_url(
                        item=work.wikidata,
                        ol_id=work.ol_work,
                        title=expression.title,
                        author=author,
                        language=expression.language,
                    )
                    fetched = _picture(url) if url else None
                except (OSError, json.JSONDecodeError, KeyError, Unavailable) as error:
                    self.stdout.write(f"{label}: Wikidata failed ({error}); left for the next run")
                    time.sleep(PAUSE)
                    continue
            if fetched is None or url is None:
                self.stdout.write(f"{label}: no cover on Wikidata")
                time.sleep(PAUSE)
                continue
            data, kind = fetched
            edition = expression.editions.filter(cover="").order_by("id").first()
            if edition is None:
                edition = Edition(expression=expression)
            edition.cover_source = url
            edition.cover.save(f"{work.slug}.{kind}", ContentFile(data), save=True)
            kept += 1
            self.stdout.write(f"{label}: kept {edition.cover.name} from {source}")
            time.sleep(PAUSE)
        self.stdout.write(self.style.SUCCESS(f"Kept {kept} of {len(works)} covers in media/book_covers/."))
