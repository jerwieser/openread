from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render

from catalogue.selectors import books_for_discover, categories, present_works, search_works
from common.languages import reading_languages
from tracks.models import Track
from tracks.selectors import public_tracks


def home(request):
    if request.user.is_authenticated:
        return redirect("discover")
    languages = reading_languages(request)
    tracks = public_tracks()[:3]
    return render(request, "pages/home.html", {"tracks": tracks, "languages": languages})


def discover(request):
    languages = reading_languages(request)
    view = request.GET.get("view", "tracks")
    if view not in {"tracks", "books"}:
        view = "tracks"
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    tag = request.GET.get("tag", "").strip()
    tracks = public_tracks()
    if tag:
        tracks = tracks.filter(tags__contains=[tag])
    if query and view == "tracks":
        tracks = tracks.filter(title__icontains=query)
    books = []
    if view == "books":
        found = search_works(query=query, limit=24) if query else books_for_discover(category=category)
        books = present_works(works=found, languages=languages)
    tags = sorted({tag_name for row in Track.objects.filter(owner__isnull=True) for tag_name in row.tags})
    context = {
        "view": view,
        "query": query,
        "category": category,
        "tag": tag,
        "tracks": tracks,
        "books": books,
        "categories": categories(),
        "tags": tags,
    }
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
