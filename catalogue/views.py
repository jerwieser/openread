from django.http import Http404
from django.shortcuts import get_object_or_404, render

from bookshelf.models import OwnedWork, Reading
from catalogue.models import Author
from catalogue.selectors import author_books, books_for_discover, present_work, present_works, works_queryset
from common.languages import reading_languages
from reflections.models import Reflection
from tracks.models import Track
from tracks.selectors import tracks_for_cards


def _book_context(request, work):
    languages = reading_languages(request)
    card = present_work(work, languages=languages)
    reading = None
    owned = False
    if request.user.is_authenticated:
        reading = Reading.objects.filter(user=request.user, work=work).first()
        owned = OwnedWork.objects.filter(user=request.user, work=work).exists()
    on_tracks = tracks_for_cards(
        Track.objects.filter(stops__work=work, owner__isnull=True, retired_at__isnull=True)
        .distinct()
        .order_by("position", "title")
    )
    return {
        "book": card,
        "reading": reading,
        "owned": owned,
        "tracks": on_tracks,
        "statuses": Reading.Status,
        "span": _edition_span(card),
    }


def _edition_span(card) -> str:
    years = [edition.year for expression in card.expressions for edition in expression.editions if edition.year]
    if not years:
        return ""
    oldest, newest = min(years), max(years)
    if oldest == newest:
        return str(oldest)
    return f"{oldest} to {newest}"


def book(request, slug: str):
    work = get_object_or_404(works_queryset(), slug=slug)
    readers = (
        Reading.objects.filter(work=work, status__in=[Reading.Status.READING, Reading.Status.FINISHED])
        .select_related("user")
        .order_by("status", "user__name")
    )
    reflections = (
        Reflection.objects.filter(work=work, status=Reflection.Status.PUBLISHED)
        .select_related("user")
        .order_by("-written_on", "-created_at")
    )
    context = _book_context(request, work)
    languages = sorted(
        context["book"].expressions,
        key=lambda expression: (not expression.original, -len(expression.editions), expression.language_name),
    )
    context["languages"] = languages
    context["language_preview"] = languages[:5]
    context["readers"] = readers
    context["reflections"] = reflections
    return render(request, "catalogue/book.html", context)


def _suggestions(request, work, card):
    """Other books by the same authors, then other books in the same category."""
    languages = reading_languages(request)
    seen = {work.id}
    found = []
    for person in work.authors.all():
        for item in author_books(author=person, languages=languages):
            if item.id in seen:
                continue
            seen.add(item.id)
            found.append(item)
            if len(found) == 12:
                break
        if len(found) == 12:
            break
    more = present_works(works=found, languages=languages)
    category = work.categories[0] if work.categories else ""
    similar = []
    if category:
        same = books_for_discover(category=category, limit=24, languages=languages)
        picked = [item for item in same if item.id not in seen][:12]
        similar = present_works(works=picked, languages=languages)
    original = next(
        (
            expression.title
            for expression in card.expressions
            if expression.original and expression.title and expression.title != card.title
        ),
        "",
    )
    return more, similar, category.title() if category else "", original


def quick(request, slug: str):
    work = get_object_or_404(works_queryset(), slug=slug)
    context = _book_context(request, work)
    more, similar, category, original = _suggestions(request, work, context["book"])
    context["more_by_author"] = more
    context["similar"] = similar
    context["category_label"] = category
    context["original_title"] = original
    return render(request, "catalogue/quick.html", context)


def author(request, slug: str):
    person = Author.objects.filter(slug=slug).first()
    if person is None:
        raise Http404("No author with that name.")
    languages = reading_languages(request)
    works = author_books(author=person, languages=languages)
    return render(
        request,
        "catalogue/author.html",
        {
            "author": person,
            "books": present_works(works=works, languages=languages),
        },
    )
