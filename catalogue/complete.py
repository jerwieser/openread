"""Fill in the languages and editions a work doesn't have yet.

Titles come from Wikidata, for a work that has an item and at most two titles. Editions come from
Open Library, for a work that has an id there and no edition from there yet. Only what is missing
is fetched, so a finished run has nothing to do.
"""

import re
import time

from django.db import transaction
from django.db.models import Count, Q

from catalogue.clients.openlibrary import BASE, get_json, isbn13
from catalogue.clients.wikidata import titles as wikidata_titles
from catalogue.models import Edition, Expression, Work
from common.languages import LANGUAGE_CODE, from_marc

YEAR = re.compile(r"\b(1[4-9]\d\d|20\d\d)\b")
PAUSE = 1.0


def edition_from_open_library(entry: dict) -> dict:
    """Keep one language, one ISBN, the publisher and the year. A bilingual edition is in neither."""
    codes = [lang.get("key", "").rsplit("/", 1)[-1] for lang in entry.get("languages") or []]
    isbns = [code for code in (isbn13(value) for value in entry.get("isbn_13", []) + entry.get("isbn_10", [])) if code]
    year = YEAR.search(entry.get("publish_date") or "")
    publisher = ((entry.get("publishers") or [""])[0] or "")[:300]
    return {
        "ol_edition": entry.get("key", "").rsplit("/", 1)[-1],
        "isbn": isbns[0] if isbns else None,
        "language": from_marc(codes[0]) if len(codes) == 1 else None,
        "publisher": publisher or None,
        "year": int(year.group()) if year else None,
    }


def editions_of(ol_id: str) -> list[dict]:
    """Return every edition Open Library lists for this work, a page at a time."""
    entries: list[dict] = []
    while True:
        page = get_json(f"{BASE}/works/{ol_id}/editions.json", {"limit": 1000, "offset": len(entries)}, timeout=60)
        entries += page.get("entries") or []
        if not (page.get("links") or {}).get("next") or not page.get("entries"):
            return entries


def works_without_titles():
    """Works with a Wikidata item and at most two titles."""
    rich = (
        Expression.objects.exclude(title="")
        .values("work_id")
        .annotate(count=Count("id"))
        .filter(count__gt=2)
        .values("work_id")
    )
    return Work.objects.filter(wikidata__isnull=False).exclude(id__in=rich).order_by("slug")


def works_without_editions():
    """Works on Open Library that have no edition from there yet. A cover alone doesn't count."""
    have = Edition.objects.exclude(ol_edition="").exclude(ol_edition__isnull=True).values("expression__work_id")
    return Work.objects.filter(ol_work__isnull=False).exclude(id__in=have).order_by("slug")


def apply_titles(work: Work, language: str | None, titled: dict[str, str]) -> int:
    """Add this work's titles, one language each. A curated work keeps a title it already has."""
    keep = work.is_curated
    added = 0
    with transaction.atomic():
        if language and LANGUAGE_CODE.fullmatch(language):
            Expression.objects.filter(work=work, is_original=True).exclude(language=language).update(is_original=False)
            expression, created = Expression.objects.get_or_create(
                work=work,
                language=language,
                defaults={"title": "", "is_original": True, "year": work.year},
            )
            expression.is_original = True
            title = (titled.get(language) or "")[:500]
            if title and not (keep and expression.title):
                expression.title = title
            if expression.year is None:
                expression.year = work.year
            expression.save()
            added += int(created)
        for code, title in titled.items():
            if code == language or not LANGUAGE_CODE.fullmatch(code) or not title:
                continue
            expression, created = Expression.objects.get_or_create(
                work=work,
                language=code,
                defaults={"title": title[:500], "is_original": False},
            )
            if not created and not (keep and expression.title):
                expression.title = title[:500]
                expression.save(update_fields=["title", "updated_at"])
            added += int(created)
    return added


def save_editions(work: Work, records: list[dict]) -> int:
    """Save editions under the expression in their language. An ISBN already stored stays where it is."""
    placed = [record for record in records if record.get("language") and record.get("ol_edition")]
    keys = [record["ol_edition"] for record in placed]
    isbns = [record["isbn"] for record in placed if record.get("isbn")]
    have: dict[str, Edition] = {}
    found = Edition.objects.filter(Q(ol_edition__in=keys) | Q(isbn__in=isbns)) if keys or isbns else []
    for edition in found:
        if edition.ol_edition:
            have[edition.ol_edition] = edition
        if edition.isbn:
            have[edition.isbn] = edition
    expressions = {row.language: row for row in work.expressions.all()}
    added = 0
    with transaction.atomic():
        for record in placed:
            edition = have.get(record["ol_edition"]) or have.get(record["isbn"] or "")
            if edition is None:
                expression = expressions.get(record["language"])
                if expression is None:
                    expression = Expression.objects.create(work=work, language=record["language"], title="")
                    expressions[record["language"]] = expression
                edition = Edition(expression=expression)
                added += 1
            for field in ("ol_edition", "isbn", "publisher", "year"):
                value = record[field]
                if value is None:
                    continue
                if field == "isbn" and value in have and have[value] is not edition:
                    continue
                setattr(edition, field, value)
            edition.save()
            have[record["ol_edition"]] = edition
            if edition.isbn:
                have[edition.isbn] = edition
    return added


def ol_ids(work: Work) -> list[str]:
    return [item for item in [work.ol_work, *(work.other_ol_works or [])] if item]


def fill(
    *,
    limit: int | None = None,
    pause: float = PAUSE,
    fetch_titles=wikidata_titles,
    fetch_editions=editions_of,
    write=print,
) -> dict[str, int]:
    """Fetch the missing titles, then the missing editions. One book's failure waits for the next run."""
    counts = {"titles": 0, "editions": 0, "missed": 0}
    pending = list(works_without_titles()[:limit])
    if pending:
        write(f"Asking Wikidata for the titles of {len(pending)} books…")
        try:
            found = fetch_titles([work.wikidata for work in pending if work.wikidata])
        except Exception as error:
            write(f"The titles failed ({error!r}); they wait for the next run.")
            found = {}
        for work in pending:
            entry = found.get(work.wikidata or "")
            if not entry:
                continue
            counts["titles"] += apply_titles(work, entry.get("language"), entry.get("titles") or {})
        write(f"Wikidata has titles for {sum(1 for work in pending if work.wikidata in found)} of them.")

    pending = list(works_without_editions()[:limit])
    if pending:
        write(f"Asking Open Library for the editions of {len(pending)} books…")
    for index, work in enumerate(pending, start=1):
        try:
            records = [edition_from_open_library(entry) for ol_id in ol_ids(work) for entry in fetch_editions(ol_id)]
            added = save_editions(work, records)
            counts["editions"] += added
            write(f"[{index}/{len(pending)}] {work.slug}: {len(records)} editions, {added} new")
        except Exception as error:
            counts["missed"] += 1
            write(f"[{index}/{len(pending)}] {work.slug}: failed ({error!r}); left for the next run")
        if pause and index < len(pending):
            time.sleep(pause)
    if counts["missed"]:
        write(f"{counts['missed']} books' editions wait for the next run.")
    return counts
