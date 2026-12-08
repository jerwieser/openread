from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from bookshelf.models import Reading
from catalogue.models import Work
from catalogue.selectors import present_works, search_works
from common.http import login_required
from common.languages import reading_languages
from tracks.backdrops import for_track
from tracks.forms import FollowForm, SkipForm, TrackForm
from tracks.models import Track, TrackFollow
from tracks.selectors import follow_for, ordered_works, progress_for, skipped_ids, track_with_stops
from tracks.services import follow_set, skip_set, track_create, track_delete, track_update


def _year_label(card) -> str:
    if card.year is None:
        return ""
    year = f"{-card.year} BC" if card.year < 0 else str(card.year)
    return f"c. {year}" if card.approximate else year


def detail(request, slug: str):
    track = track_with_stops(slug)
    if track is None or (track.is_retired and not _can_see_retired(request, track)):
        raise Http404("No track with that name.")
    languages = reading_languages(request)
    works = ordered_works(track)
    cards = {card.work.id: card for card in present_works(works=works, languages=languages)}
    skipped = skipped_ids(user=request.user, track=track)
    statuses = {}
    done, total, nxt = (0, len(works), None)
    if request.user.is_authenticated:
        done, total, nxt = progress_for(user=request.user, track=track)
        statuses = dict(Reading.objects.filter(user=request.user, work__in=works).values_list("work_id", "status"))
    follow = follow_for(user=request.user, track=track)
    following = bool(follow and follow.state == TrackFollow.State.FOLLOWING)
    stops = []
    for number, stop in enumerate(track.stops.all(), start=1):
        card = cards.get(stop.work_id)
        if card is None:
            continue
        stops.append(
            {
                "number": number,
                "title": card.title,
                "authors": card.authors,
                "year": _year_label(card),
                "cover": card.cover,
                "url": card.work.get_absolute_url(),
                "slug": card.slug,
                "note": stop.note,
                "window": stop.canon_window,
                "skipped": stop.work_id in skipped,
                "finished": statuses.get(stop.work_id) == Reading.Status.FINISHED,
                "up_next": bool(following and nxt and nxt.id == stop.work_id),
            }
        )
    dated = [card for card in cards.values() if card.year is not None]
    span = ""
    if len(dated) > 1:
        oldest = min(dated, key=lambda card: card.year)
        newest = max(dated, key=lambda card: card.year)
        span = f"{_year_label(oldest)} – {_year_label(newest)}"
    next_stop = next((stop for stop in stops if nxt and stop["slug"] == nxt.slug), None)
    return render(
        request,
        "tracks/detail.html",
        {
            "track": track,
            "stops": stops,
            "follow": follow,
            "done": done,
            "total": total or len(stops),
            "span": span,
            "next_stop": next_stop,
            "has_notes": any(stop["note"] for stop in stops),
            "finished_count": sum(1 for stop in stops if stop["finished"]),
        },
    )


def _can_see_retired(request, track: Track) -> bool:
    if track.owner_id and request.user.is_authenticated and track.owner_id == request.user.id:
        return True
    if not request.user.is_authenticated:
        return False
    return TrackFollow.objects.filter(user=request.user, track=track).exists()


@login_required
@require_POST
def follow(request, slug: str):
    track = _track_or_404(slug)
    form = FollowForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose what to do with this track.", status=422)
    follow_set(user=request.user, track=track, state=form.cleaned_data["state"])
    return redirect(track)


@login_required
@require_POST
def skip(request, slug: str, work_slug: str):
    track = _track_or_404(slug)
    work = get_object_or_404(Work, slug=work_slug)
    form = SkipForm(request.POST)
    if not form.is_valid():
        return HttpResponse("Choose a reason.", status=422)
    try:
        skip_set(user=request.user, track=track, work=work, reason=form.cleaned_data["reason"])
    except ValidationError as exc:
        return HttpResponse(exc.messages[0], status=422)
    return redirect(track)


@login_required
@require_POST
def create(request):
    track = track_create(owner=request.user, title="Untitled track", description="", works=[])
    return redirect("tracks:edit", slug=track.slug)


@login_required
@require_http_methods(["GET", "POST"])
def edit(request, slug: str):
    track = _own_track(request, slug)
    languages = reading_languages(request)
    if request.method == "POST":
        form = TrackForm(request.POST, request.FILES, track=track)
        if form.is_valid():
            works = _works_for_slugs(form.cleaned_data["slugs"])
            try:
                track_update(
                    user=request.user,
                    track=track,
                    title=form.cleaned_data["title"],
                    description=form.cleaned_data["description"],
                    works=works,
                    backdrop=form.cleaned_data["backdrop"],
                    image=form.cleaned_data.get("image"),
                )
            except PermissionDenied:
                raise Http404 from None
            messages.success(request, "Track saved.")
            return redirect(track)
        posted = [part.strip() for part in request.POST.get("slugs", "").split(",") if part.strip()]
        works = _works_for_slugs(posted)
    else:
        slugs = list(track.stops.order_by("position").values_list("work__slug", flat=True))
        form = TrackForm(
            track=track,
            initial={
                "title": track.title,
                "description": track.description,
                "slugs": ",".join(slugs),
                "backdrop": for_track(track),
            },
        )
        works = ordered_works(track)
    books = present_works(works=works, languages=languages)
    return render(request, "tracks/edit.html", {"track": track, "form": form, "books": books})


@login_required
def search(request):
    languages = reading_languages(request)
    found = search_works(query=request.GET.get("q", ""), limit=8, cards=True)
    return render(
        request,
        "tracks/search_results.html",
        {"books": present_works(works=found, languages=languages)},
    )


@login_required
@require_POST
def delete(request, slug: str):
    track = _own_track(request, slug)
    track_delete(user=request.user, track=track)
    messages.info(request, "Track deleted.")
    return redirect("bookshelf:index")


def _track_or_404(slug: str) -> Track:
    track = Track.objects.filter(slug=slug).first()
    if track is None:
        raise Http404("No track with that name.")
    return track


def _own_track(request, slug: str) -> Track:
    track = _track_or_404(slug)
    if track.owner_id != request.user.id:
        raise Http404("No track with that name.")
    return track


def _works_for_slugs(slugs: list[str]) -> list[Work]:
    found = {work.slug: work for work in Work.objects.filter(slug__in=slugs)}
    return [found[slug] for slug in slugs if slug in found]
