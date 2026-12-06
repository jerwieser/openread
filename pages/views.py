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
from tracks.models import Track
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
    catalogue = list(tracks_for_cards(public_tracks()))
    by_slug = {track.slug: track for track in catalogue}
    featured = [by_slug[slug] for slug in FEATURED_TRACKS if slug in by_slug] or catalogue[:3]
    tags = []
    seen = set()
    for track in catalogue:
        for tag in track.tags:
            key = tag.casefold()
            if key not in seen:
                seen.add(key)
                tags.append(tag)
    return render(
        request,
        "pages/home.html",
        {
            "tracks": featured,
            "track_count": len(catalogue),
            "tag_count": len(seen),
            "tags": tags[:8],
        },
    )


def _track_page(request, page: int):
    query = request.GET.get("q", "").strip()
    tag = request.GET.get("tag", "").strip()
    found = public_tracks()
    if tag:
        found = found.filter(tags__contains=[tag])
    if query:
        found = found.filter(title__icontains=query)
    start = (page - 1) * TRACK_PAGE
    rows = list(tracks_for_cards(found)[start : start + TRACK_PAGE + 1])
    return rows[:TRACK_PAGE], len(rows) > TRACK_PAGE


def _book_page(request, page: int):
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    languages = reading_languages(request)
    start = (page - 1) * PAGE
    if query:
        found = search_works(query=query, limit=PAGE + 1, offset=start, languages=languages, covers=True)
    else:
        found = list(books_for_discover(category=category, limit=PAGE + 1, offset=start, languages=languages))
    more = len(found) > PAGE
    return present_works(works=found[:PAGE], languages=languages), more


def _track_count(request) -> int:
    query = request.GET.get("q", "").strip()
    tag = request.GET.get("tag", "").strip()
    found = public_tracks()
    if tag:
        found = found.filter(tags__contains=[tag])
    if query:
        found = found.filter(title__icontains=query)
    return found.count()


def _book_count(request) -> int:
    category = request.GET.get("category", "").strip()
    languages = reading_languages(request)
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
    tag = request.GET.get("tag", "").strip()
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
    tags = sorted({tag_name for row in Track.objects.filter(owner__isnull=True) for tag_name in row.tags})
    context = {
        "view": view,
        "query": query,
        "category": category,
        "tag": tag,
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
        "tags": tags,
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
