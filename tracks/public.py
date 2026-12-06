"""Copy public tracks from openread.cloud, with their covers and books.

A book already stored under the same slug, Open Library id or Wikidata item is reused. A book that
is missing is added, with its cover and one edition, so it can appear in the lists.
"""

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from catalogue.models import Edition, Work, WorkAuthor
from catalogue.services import author_get_or_create, expression_add, work_create
from tracks.models import Track, TrackStop

TRACKS = ("french-revolution", "tour-de-france", "modern-art", "english-novel", "great-russians")
DIFFICULTIES = {choice.value for choice in Work.Difficulty}


def _publication(work: Work) -> bool:
    return (
        Edition.objects.filter(expression__work=work)
        .filter(Q(isbn__gt="") | Q(publisher__gt="") | Q(ol_edition__gt="") | Q(year__isnull=False))
        .exists()
    )


def _has_cover(work: Work) -> bool:
    return Edition.objects.filter(expression__work=work).exclude(cover="").exists()


def store_work(
    data: dict,
    *,
    expressions: list[dict] | None = None,
    edition: dict | None = None,
    cover: tuple[bytes, str] | None = None,
) -> Work:
    """Add this book, or fill in a cover and an edition on the copy we already have."""
    work = Work.objects.filter(slug=data["slug"]).first()
    ol_id = data.get("olWork") or None
    qid = data.get("wikidata") or None
    if work is None and ol_id:
        work = Work.objects.filter(ol_work=ol_id).first()
    if work is None and qid:
        work = Work.objects.filter(wikidata=qid).first()
    authors = [row["name"] for row in data.get("authors") or [] if row.get("name")]
    language = (data.get("language") or "en").lower()
    difficulty = data.get("difficulty") or ""
    if difficulty not in DIFFICULTIES:
        difficulty = ""
    if work is None:
        work = work_create(
            title=data["title"],
            author_name=authors[0] if authors else "Unknown author",
            year=data.get("year"),
            language=language,
            difficulty=difficulty,
            categories=list(data.get("categories") or []),
            source=Work.Source.CATALOGUE,
            ol_work=ol_id if ol_id and not Work.objects.filter(ol_work=ol_id).exists() else None,
            url=data.get("url") or "",
            is_curated=bool(data.get("curated")),
            is_year_approximate=bool(data.get("approximate")),
        )
        if work.slug != data["slug"] and not Work.objects.filter(slug=data["slug"]).exists():
            work.slug = data["slug"][:200]
        for position, name in enumerate(authors[1:], start=1):
            WorkAuthor.objects.get_or_create(
                work=work,
                author=author_get_or_create(name=name),
                defaults={"position": position},
            )
    changed = []
    if qid and not work.wikidata and not Work.objects.filter(wikidata=qid).exclude(pk=work.pk).exists():
        work.wikidata = qid
        changed.append("wikidata")
    if ol_id and not work.ol_work and not Work.objects.filter(ol_work=ol_id).exclude(pk=work.pk).exists():
        work.ol_work = ol_id
        changed.append("ol_work")
    if data.get("url") and not work.url:
        work.url = data["url"]
        changed.append("url")
    if changed or work.slug == data["slug"]:
        work.save()

    for row in expressions or []:
        code = (row.get("language") or "").lower()
        title = (row.get("title") or "").strip()
        if code and title and code != language:
            expression_add(work=work, language=code, title=title[:500], year=row.get("year"))
    for code, title in (data.get("titles") or {}).items():
        if code and title and code != language:
            expression_add(work=work, language=code, title=str(title)[:500])

    original = work.expressions.filter(is_original=True).first() or work.expressions.first()
    if original is not None and edition and not _publication(work):
        isbn = edition.get("isbn") or None
        ol_edition = edition.get("olEdition") or None
        if isbn and Edition.objects.filter(isbn=isbn).exists():
            isbn = None
        if ol_edition and Edition.objects.filter(ol_edition=ol_edition).exists():
            ol_edition = None
        Edition.objects.create(
            expression=original,
            isbn=isbn,
            ol_edition=ol_edition,
            publisher=(edition.get("publisher") or "")[:300],
            year=edition.get("year") or data.get("year"),
            cover_source=data.get("cover") or "",
        )
    elif original is not None and not _publication(work) and data.get("year"):
        Edition.objects.create(expression=original, year=data["year"], cover_source=data.get("cover") or "")

    if cover and original is not None and not _has_cover(work):
        target = (
            Edition.objects.filter(expression__work=work)
            .filter(Q(isbn__gt="") | Q(publisher__gt="") | Q(ol_edition__gt="") | Q(year__isnull=False))
            .order_by("id")
            .first()
        ) or original.editions.order_by("id").first()
        if target is None:
            target = Edition(expression=original, year=data.get("year"), cover_source=data.get("cover") or "")
        data_bytes, kind = cover
        if data.get("cover") and not target.cover_source:
            target.cover_source = data["cover"]
        target.cover.save(f"{work.slug}.{kind}", ContentFile(data_bytes), save=True)
    return work


def store_track(data: dict, works: dict[str, Work], *, cover: tuple[bytes, str] | None = None) -> Track:
    """Add the track and its stops, in the order they were published on openread.cloud."""
    track, _created = Track.objects.get_or_create(
        slug=data["id"],
        defaults={
            "title": data["title"][:120],
            "tagline": (data.get("tagline") or "")[:200],
            "description": data.get("description") or "",
            "tags": list(data.get("tags") or []),
            "position": TRACKS.index(data["id"]) + 1 if data["id"] in TRACKS else 0,
        },
    )
    track.title = data["title"][:120]
    track.tagline = (data.get("tagline") or "")[:200]
    track.description = data.get("description") or ""
    track.tags = list(data.get("tags") or [])
    track.owner = None
    track.retired_at = None
    if data["id"] in TRACKS:
        track.position = TRACKS.index(data["id"]) + 1
    track.save()
    if cover and not track.image:
        data_bytes, kind = cover
        track.image.save(f"{track.slug}.{kind}", ContentFile(data_bytes), save=True)
    track.stops.all().delete()
    stops = []
    seen: set[str] = set()
    for row in data.get("works") or []:
        work = works.get(row["slug"])
        if work is None or row["slug"] in seen:
            continue
        seen.add(row["slug"])
        position = len(stops) + 1
        stops.append(
            TrackStop(
                track=track,
                work=work,
                position=position,
                canon_window=(row.get("window") or "")[:200],
                note=row.get("note") or "",
            )
        )
    TrackStop.objects.bulk_create(stops)
    return track


@transaction.atomic
def store_catalogue(
    tracks: list[dict],
    books: dict[str, dict],
    extras: dict[str, dict],
    track_covers: dict[str, tuple[bytes, str]] | None = None,
) -> list[Track]:
    """Store books first, then the tracks that point at them. `extras` is keyed by book slug."""
    stored: dict[str, Work] = {}
    for slug, data in books.items():
        extra = extras.get(slug) or {}
        stored[slug] = store_work(
            data,
            expressions=extra.get("expressions"),
            edition=extra.get("edition"),
            cover=extra.get("cover"),
        )
    saved = []
    covers = track_covers or {}
    for data in tracks:
        works = {row["slug"]: stored[row["slug"]] for row in data.get("works") or [] if row["slug"] in stored}
        saved.append(store_track(data, works, cover=covers.get(data["id"])))
    return saved
