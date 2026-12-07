from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.forms import OwnedForm, StatusForm
from bookshelf.imports import SOURCES, parse_export
from bookshelf.models import OwnedWork, Reading
from bookshelf.services import import_statuses, owned_set, reading_set
from catalogue.selectors import present_work, present_works, works_queryset
from common.http import login_required
from common.languages import reading_languages
from tracks.models import Track, TrackFollow
from tracks.selectors import progress_for, tracks_for_cards

SHELVES = (
    ("reading", "Reading now"),
    ("want", "Want to read"),
    ("finished", "Finished"),
    ("stopped", "Stopped"),
    ("owned", "Owned"),
    ("tracks", "Tracks"),
)


@login_required
def index(request):
    languages = reading_languages(request)
    rows = Reading.objects.filter(user=request.user).select_related("work").order_by("-updated_at")
    works = works_queryset().filter(id__in=[row.work_id for row in rows])
    by_id = {work.id: work for work in works}
    grouped = {status: [] for status in Reading.Status.values}
    for row in rows:
        work = by_id.get(row.work_id)
        if work is None:
            continue
        grouped[row.status].append(present_work(work, languages=languages))
    reading_now = grouped[Reading.Status.READING] + grouped[Reading.Status.PAUSED]
    owned_ids = list(OwnedWork.objects.filter(user=request.user).values_list("work_id", flat=True))
    owned = present_works(works=works_queryset().filter(id__in=owned_ids), languages=languages)
    follows = list(TrackFollow.objects.filter(user=request.user).select_related("track").order_by("track__title"))
    up_next_ids = set()
    followed = []
    for follow in follows:
        done, total, nxt = progress_for(user=request.user, track=follow.track)
        if follow.state == TrackFollow.State.FOLLOWING and nxt is not None:
            up_next_ids.add(nxt.id)
        followed.append({"follow": follow, "done": done, "total": total})
    want = grouped[Reading.Status.WANT]
    up_next = [card for card in want if card.work.id in up_next_ids]
    picks = [card for card in want if card.work.id not in up_next_ids]
    track_ids = [item["follow"].track_id for item in followed]
    own = list(Track.objects.filter(owner=request.user).order_by("-updated_at"))
    prepared = {
        track.id: track
        for track in tracks_for_cards(Track.objects.filter(id__in=[*track_ids, *(row.id for row in own)]))
    }
    groups = {"following": [], "saved": [], "paused": [], "completed": []}
    for item in followed:
        track = prepared.get(item["follow"].track_id)
        if track is None or item["follow"].state not in groups:
            continue
        groups[item["follow"].state].append({"track": track, "done": item["done"], "total": item["total"]})
    groups["following"].extend(groups["paused"])
    counts = {
        "reading": len(reading_now),
        "want": len(want),
        "finished": len(grouped[Reading.Status.FINISHED]),
        "stopped": len(grouped[Reading.Status.STOPPED]),
        "owned": len(owned),
        "tracks": len(follows) + len(own),
    }
    shelf = request.GET.get("shelf", "")
    if shelf not in counts:
        shelf = next((key for key, _label in SHELVES if counts[key]), "reading")
    template = "bookshelf/index.html"
    if request.htmx and request.headers.get("HX-Target") == "bookshelf-body":
        template = "bookshelf/index.html#bookshelf-body"
    return render(
        request,
        template,
        {
            "shelf": shelf,
            "pills": [(key, label, counts[key]) for key, label in SHELVES],
            "reading_now": reading_now,
            "up_next": up_next,
            "picks": picks,
            "finished": grouped[Reading.Status.FINISHED],
            "stopped": grouped[Reading.Status.STOPPED],
            "owned": owned,
            "following": groups["following"],
            "saved": groups["saved"],
            "completed": groups["completed"],
            "own_tracks": [prepared[row.id] for row in own if row.id in prepared],
        },
    )


@login_required
@require_POST
def set_status(request, slug: str):
    work = get_object_or_404(works_queryset(), slug=slug)
    form = StatusForm(request.POST)
    if not form.is_valid():
        return render(request, "includes/book_status.html", _status_context(request, work), status=422)
    reading_set(user=request.user, work=work, status=form.cleaned_data["status"])
    if request.htmx:
        return render(request, "includes/book_status.html", _status_context(request, work))
    return redirect(work)


@login_required
@require_POST
def set_owned(request, slug: str):
    work = get_object_or_404(works_queryset(), slug=slug)
    form = OwnedForm(request.POST)
    if form.is_valid():
        owned_set(user=request.user, work=work, owned=form.cleaned_data["owned"])
    if request.htmx:
        owned = OwnedWork.objects.filter(user=request.user, work=work).exists()
        return render(
            request,
            "includes/book_owned.html",
            {"book": present_work(work, languages=reading_languages(request)), "owned": owned},
        )
    return redirect(work)


def _status_context(request, work):
    reading = Reading.objects.filter(user=request.user, work=work).first()
    return {
        "book": present_work(work, languages=reading_languages(request)),
        "reading": reading,
        "statuses": Reading.Status,
    }


@login_required
@require_http_methods(["GET", "POST"])
def import_books(request):
    return render_import(request, welcome=False)


def render_import(request, *, welcome: bool):
    """Goodreads and The StoryGraph are separate uploads. Signup can skip the whole step."""
    source_key = request.POST.get("source") or request.GET.get("source") or ""
    source = SOURCES.get(source_key)
    back = "accounts:welcome_import" if welcome else "bookshelf:import"

    if request.method == "POST" and request.POST.get("confirm"):
        stored = request.session.get("import_preview") or []
        works = {work.slug: work for work in works_queryset().filter(slug__in=[row["slug"] for row in stored])}
        rows = [(works[row["slug"]], row["status"]) for row in stored if row["slug"] in works]
        counts = import_statuses(user=request.user, rows=rows, replace=request.POST.get("replace") == "1")
        name = request.session.get("import_source_name") or "your export"
        request.session.pop("import_preview", None)
        request.session.pop("import_source_name", None)
        request.import_applied = True
        messages.success(
            request,
            f"Imported {counts['added']} books from {name}"
            + (f", updated {counts['replaced']}" if counts["replaced"] else "")
            + (f", left {counts['kept']} as they were" if counts["kept"] else "")
            + ".",
        )
        return redirect("discover" if welcome else "bookshelf:index")

    if request.method == "POST" and request.FILES.get("export"):
        if source is None:
            messages.error(request, "Choose Goodreads or The StoryGraph.")
            return redirect(back)
        upload = request.FILES["export"]
        try:
            text = upload.read().decode("utf-8-sig")
            matched = parse_export(text, source_key)
        except (UnicodeDecodeError, ValidationError) as exc:
            message = exc.messages[0] if isinstance(exc, ValidationError) else "Save the export as UTF-8 CSV."
            messages.error(request, message)
            return redirect(f"{reverse(back)}?source={source_key}")
        found = [row for row in matched if row.work is not None]
        request.session["import_preview"] = [
            {"slug": row.work.slug, "status": row.status, "title": row.title} for row in found
        ]
        request.session["import_source_name"] = source["name"]
        request.session.modified = True
        groups = []
        for value, label in Reading.Status.choices:
            these = [row for row in found if row.status == value]
            if these:
                groups.append({"status": value, "label": label, "rows": these})
        return render(
            request,
            "bookshelf/import.html",
            {
                "source": source,
                "source_key": source_key,
                "matched": found,
                "missing": [row for row in matched if row.work is None],
                "groups": groups,
                "welcome": welcome,
                "statuses": Reading.Status,
            },
        )

    return render(
        request,
        "bookshelf/import.html",
        {
            "sources": SOURCES,
            "source": source,
            "source_key": source_key,
            "matched": None,
            "missing": [],
            "groups": [],
            "welcome": welcome,
            "statuses": Reading.Status,
        },
    )
