from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render

from catalogue.selectors import (
    books_for_discover,
    categories,
    for_languages,
    present_works,
    search_works,
    with_covers,
    with_editions,
    works_queryset,
)
from common.languages import reading_languages
from tracks.selectors import public_tracks, tracks_for_cards

FEATURED_TRACKS = ("french-revolution", "tour-de-france", "modern-art")
PAGE = 108
TRACK_PAGE = 12


def _shelf_books(request, limit: int = 9):
    languages = reading_languages(request)
    works = list(
        with_editions(
            with_covers(works_queryset().filter(difficulty="approachable", expressions__language__in=languages))
        ).order_by("slug")[:limit]
    )
    if not works:
        works = list(books_for_discover(limit=limit, languages=languages))
    return present_works(works=works, languages=languages)


def home(request):
    if request.htmx:
        return render(request, "pages/home_books.html", {"books": _shelf_books(request)})
    if request.user.is_authenticated:
        return redirect("discover")
    catalogue = public_tracks()
    featured = list(tracks_for_cards(catalogue.filter(slug__in=FEATURED_TRACKS)))
    by_slug = {track.slug: track for track in featured}
    featured = [by_slug[slug] for slug in FEATURED_TRACKS if slug in by_slug]
    if not featured:
        featured = list(tracks_for_cards(catalogue)[:3])
    tags = []
    seen = set()
    track_count = 0
    for row in catalogue.values_list("tags", flat=True).iterator(chunk_size=500):
        track_count += 1
        for tag in row or []:
            key = tag.casefold()
            if key not in seen:
                seen.add(key)
                tags.append(tag)
    return render(
        request,
        "pages/home.html",
        {
            "tracks": featured,
            "track_count": track_count,
            "tag_count": len(seen),
            "tags": tags[:8],
        },
    )


def _selected_tags(request) -> list[str]:
    """Tags the reader stacked, from ?tags=cycling,france and the older ?tag=."""
    found = []
    for part in request.GET.get("tags", "").split(","):
        part = part.strip()
        if part and part not in found:
            found.append(part)
    single = request.GET.get("tag", "").strip()
    if single and single not in found:
        found.append(single)
    return found


def _tracks_matching(request):
    """Public tracks that have every chosen tag, and every word in the search."""
    found = public_tracks()
    for tag in _selected_tags(request):
        found = found.filter(tags__contains=[tag])
    words = request.GET.get("q", "").split()
    if not words:
        return found
    found = found.prefetch_related("stops__work__authors", "stops__work__expressions")
    matched = []
    for track in found:
        parts = [track.title, track.tagline, track.description, *track.tags]
        for stop in track.stops.all():
            parts.extend(expression.title for expression in stop.work.expressions.all())
            parts.extend(author.name for author in stop.work.authors.all())
        haystack = " ".join(part for part in parts if part).casefold()
        if all(word.casefold() in haystack for word in words):
            matched.append(track.id)
    return public_tracks().filter(id__in=matched)


def _offered_tags(selected: list[str]) -> list[tuple[str, int]]:
    """Tags still on the tracks the chosen tags leave, most used first."""
    found = public_tracks()
    for tag in selected:
        found = found.filter(tags__contains=[tag])
    counts: dict[str, int] = {}
    for row in found.only("tags"):
        for name in row.tags:
            if name not in selected:
                counts[name] = counts.get(name, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))


def _tag_chips(selected: list[str]):
    picked = []
    for tag in selected:
        rest = [item for item in selected if item != tag]
        picked.append({"name": tag, "tags": ",".join(rest)})
    shown = []
    extra = []
    for index, (name, count) in enumerate(_offered_tags(selected)):
        chip = {"name": name, "count": count, "tags": ",".join([*selected, name])}
        (shown if index < 14 else extra).append(chip)
    return picked, shown, extra


def _track_page(request, page: int):
    found = _tracks_matching(request)
    start = (page - 1) * TRACK_PAGE
    rows = list(tracks_for_cards(found)[start : start + TRACK_PAGE + 1])
    return rows[:TRACK_PAGE], len(rows) > TRACK_PAGE


def _book_page(request, page: int):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    languages = reading_languages(request)
    start = (page - 1) * PAGE
    if query:
        found = search_works(
            query=query, category=category, limit=PAGE + 1, offset=start, languages=languages, covers=True
        )
    else:
        found = list(books_for_discover(category=category, limit=PAGE + 1, offset=start, languages=languages))
    more = len(found) > PAGE
    return present_works(works=found[:PAGE], languages=languages), more


def _track_count(request) -> int:
    return _tracks_matching(request).count()


def _book_count(request) -> int:
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    languages = reading_languages(request)
    if query:
        return len(search_works(query=query, category=category, limit=None, languages=languages, covers=True))
    queryset = works_queryset()
    if category:
        queryset = queryset.filter(categories__contains=[category])
    return with_editions(with_covers(for_languages(queryset, languages))).count()


def discover(request):
    view = request.GET.get("view", "tracks")
    if view not in {"tracks", "books"}:
        view = "tracks"
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    selected = _selected_tags(request)
    picked, shown_tags, extra_tags = _tag_chips(selected)
    try:
        page = max(1, int(request.GET.get("page", "1")))
    except ValueError:
        page = 1
    tracks = []
    books = []
    more_tracks = False
    more_books = False
    if request.htmx and view == "books":
        books, more_books = _book_page(request, page)
    elif request.htmx:
        tracks, more_tracks = _track_page(request, page)
    context = {
        "view": view,
        "query": query,
        "category": category,
        "tags_value": ",".join(selected),
        "picked_tags": picked,
        "shown_tags": shown_tags,
        "extra_tags": extra_tags,
        "page": page,
        "next_page": page + 1,
        "more": more_books if view == "books" else more_tracks,
        "more_tracks": more_tracks,
        "more_books": more_books,
        "track_next": 2,
        "book_next": 2,
        "tracks": tracks,
        "books": books,
        "categories": categories(),
        "lazy": not request.htmx,
        "track_count": _track_count(request),
        "book_count": _book_count(request),
    }
    if request.htmx and page > 1:
        template = "discover/book_page.html" if view == "books" else "discover/track_page.html"
        return render(request, template, context)
    if request.htmx and request.headers.get("HX-Target") == "discover-body":
        return render(request, "discover/discover.html#discover-body", context)
    if request.htmx:
        return render(request, "discover/discover.html#results", context)
    return render(request, "discover/discover.html", context)


def terms(request):
    return render(request, "pages/terms.html")


def privacy(request):
    return render(request, "pages/privacy.html")


def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok", "environment": settings.ENVIRONMENT, "version": settings.IMAGE_TAG})


def not_found(request, exception):
    return render(request, "404.html", status=404)
