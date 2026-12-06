"""Books Open Library has that OpenRead does not, so a search can offer them."""

import re

from catalogue.clients.openlibrary import BASE, Unavailable, get_json
from catalogue.models import Edition, Work
from catalogue.services import work_create

COVERS = "https://covers.openlibrary.org/b/id"
OL_WORK = re.compile(r"OL\d+W")


def search_elsewhere(query: str) -> list[dict] | None:
    """Works for this search that are not stored yet. None when Open Library doesn't answer."""
    query = query.strip()
    if len(query) < 3:
        return []
    try:
        payload = get_json(
            f"{BASE}/search.json",
            {
                "q": query,
                "limit": 8,
                "fields": "key,title,author_name,first_publish_year,cover_i,edition_count",
            },
            timeout=8,
        )
    except Unavailable:
        return None
    rows = []
    for doc in payload.get("docs") or []:
        ol = str(doc.get("key") or "").rsplit("/", 1)[-1]
        title = str(doc.get("title") or "").strip()
        if not OL_WORK.fullmatch(ol) or not title:
            continue
        authors = doc.get("author_name") or []
        year = doc.get("first_publish_year")
        cover = doc.get("cover_i")
        editions = doc.get("edition_count")
        rows.append(
            {
                "ol": ol,
                "title": title[:500],
                "author": (str(authors[0]).strip() if authors else "")[:300],
                "year": year if isinstance(year, int) else None,
                "cover": f"{COVERS}/{cover}-S.jpg" if isinstance(cover, int) else "",
                "cover_id": cover if isinstance(cover, int) else None,
                "editions": editions if isinstance(editions, int) else 0,
            }
        )
    if not rows:
        return []
    ids = [row["ol"] for row in rows]
    stored = set(Work.objects.filter(ol_work__in=ids).values_list("ol_work", flat=True))
    for extras in Work.objects.filter(other_ol_works__overlap=ids).values_list("other_ol_works", flat=True):
        stored.update(extras or [])
    return [row for row in rows if row["ol"] not in stored]


def adopt(*, ol: str, title: str, author: str, year: int | None, cover_id: int | None) -> Work:
    """The work for this Open Library id, creating it the first time a reader asks."""
    if not OL_WORK.fullmatch(ol):
        raise ValueError(ol)
    found = Work.objects.filter(ol_work=ol).first() or Work.objects.filter(other_ol_works__contains=[ol]).first()
    if found is not None:
        return found
    work = work_create(
        title=title.strip() or "Untitled",
        author_name=author.strip() or "Unknown author",
        year=year,
        source=Work.Source.OPENLIBRARY,
        ol_work=ol,
    )
    if cover_id:
        original = work.expressions.filter(is_original=True).first() or work.expressions.first()
        if original is not None:
            Edition.objects.create(expression=original, cover_source=f"{COVERS}/{cover_id}-L.jpg")
    return work
