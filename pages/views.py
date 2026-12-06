import time

from django.conf import settings
from django.db import connection
from django.db.models import Count, Max, Min
from django.http import JsonResponse
from django.shortcuts import redirect, render

from catalogue.selectors import books_for_discover, categories, present_works, search_works, works_queryset
from common.languages import reading_languages
from tracks.models import Track
from tracks.selectors import public_tracks

FEATURED_TRACKS = ("french-revolution", "tour-de-france", "modern-art")
PAGE = 24
# Local only. Long enough to see the cover spinners, short enough to stay out of the way.
LAZY_DELAY = 0.7 if settings.DEBUG else 0


def _pause_for_placeholders():
    if LAZY_DELAY:
        time.sleep(LAZY_DELAY)


def _shelf_books(request, limit: int = 9):
    languages = reading_languages(request)
    works = list(works_queryset().filter(difficulty="approachable").order_by("slug")[:limit])
    if not works:
        works = list(books_for_discover(limit=limit))
    return present_works(works=works, languages=languages)


def home(request):
    if request.htmx:
        _pause_for_placeholders()
        return render(request, "pages/home_books.html", {"books": _shelf_books(request)})
    if request.user.is_authenticated:
        return redirect("discover")
    catalogue = list(
        public_tracks().annotate(
            book_count=Count("stops"),
            year_from=Min("stops__work__year"),
            year_to=Max("stops__work__year"),
        )
    )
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
            "light_nav": True,
            "tracks": featured,
            "track_count": len(catalogue),
            "tag_count": len(seen),
            "tags": tags[:8],
        },
    )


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
    tracks = public_tracks()
    if tag:
        tracks = tracks.filter(tags__contains=[tag])
    if query and view == "tracks":
        tracks = tracks.filter(title__icontains=query)
    books = []
    more = False
    if view == "books" and request.htmx:
        _pause_for_placeholders()
        languages = reading_languages(request)
        start = (page - 1) * PAGE
        if query:
            found = search_works(query=query, limit=PAGE + 1, offset=start)
        else:
            found = list(books_for_discover(category=category, limit=PAGE + 1, offset=start))
        more = len(found) > PAGE
        books = present_works(works=found[:PAGE], languages=languages)
    tags = sorted({tag_name for row in Track.objects.filter(owner__isnull=True) for tag_name in row.tags})
    context = {
        "view": view,
        "query": query,
        "category": category,
        "tag": tag,
        "page": page,
        "next_page": page + 1,
        "more": more,
        "tracks": tracks,
        "books": books,
        "categories": categories(),
        "tags": tags,
        "lazy_books": view == "books" and not request.htmx,
    }
    if request.htmx and view == "books" and page > 1:
        return render(request, "discover/book_page.html", context)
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
