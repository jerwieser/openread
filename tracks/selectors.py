from django.db.models import Count, Max, Min, Prefetch, Q

from catalogue.models import Edition, Work
from catalogue.selectors import works_queryset
from tracks.models import Track, TrackFollow, TrackSkip, TrackStop


def public_tracks():
    return Track.objects.filter(owner__isnull=True, retired_at__isnull=True).order_by("position", "title")


def _stops_with_covers():
    """Stops in reading order, with only the editions a cover can come from.

    The shelf looks for a stored cover, then a cover URL. The rest of the
    edition rows are the Open Library catalogue and are not needed here.
    """
    covers = Edition.objects.filter(Q(cover__gt="") | Q(cover_source__gt=""))
    return (
        TrackStop.objects.select_related("work")
        .prefetch_related(Prefetch("work__expressions__editions", queryset=covers))
        .order_by("position")
    )


def tracks_for_cards(queryset):
    """Tracks with their stops and covers, ready for the shelf on a card."""
    return queryset.annotate(
        book_count=Count("stops"),
        year_from=Min("stops__work__year"),
        year_to=Max("stops__work__year"),
    ).prefetch_related(Prefetch("stops", queryset=_stops_with_covers()))


def track_with_stops(slug: str) -> Track | None:
    return Track.objects.filter(slug=slug).prefetch_related(Prefetch("stops", queryset=_stops_with_covers())).first()


def ordered_works(track: Track) -> list[Work]:
    ids = list(track.stops.order_by("position").values_list("work_id", flat=True))
    if not ids:
        return []
    found = {work.id: work for work in works_queryset().filter(id__in=ids)}
    return [found[work_id] for work_id in ids if work_id in found]


def progress_for(*, user, track: Track) -> tuple[int, int, Work | None]:
    """How many stops are done, how many there are, and the next one."""
    from bookshelf.models import Reading

    works = ordered_works(track)
    if not works:
        return 0, 0, None
    skipped = set(TrackSkip.objects.filter(user=user, track=track, work__in=works).values_list("work_id", flat=True))
    finished = set(
        Reading.objects.filter(
            user=user,
            work__in=works,
            status=Reading.Status.FINISHED,
        ).values_list("work_id", flat=True)
    )
    done = 0
    nxt = None
    for work in works:
        if work.id in finished or work.id in skipped:
            done += 1
        elif nxt is None:
            nxt = work
    return done, len(works), nxt


def follow_for(*, user, track: Track) -> TrackFollow | None:
    if not user.is_authenticated:
        return None
    return TrackFollow.objects.filter(user=user, track=track).first()


def skipped_ids(*, user, track: Track) -> set[int]:
    if not user.is_authenticated:
        return set()
    return set(TrackSkip.objects.filter(user=user, track=track).values_list("work_id", flat=True))
