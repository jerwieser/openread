from catalogue.models import Work
from catalogue.selectors import works_queryset
from tracks.models import Track, TrackFollow, TrackSkip


def public_tracks():
    return Track.objects.filter(owner__isnull=True, retired_at__isnull=True).order_by("position", "title")


def track_with_stops(slug: str) -> Track | None:
    return Track.objects.filter(slug=slug).prefetch_related("stops__work").first()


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
