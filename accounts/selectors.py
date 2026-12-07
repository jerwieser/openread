from django.db.models import Prefetch, Q

from accounts.models import User
from bookshelf.models import Reading
from catalogue.selectors import works_queryset
from reflections.models import Reflection
from tracks.models import Track, TrackFollow, TrackStop


def profile_for(*, handle: str) -> User | None:
    return User.objects.filter(handle=handle, is_active=True).first()


def public_shelves(*, user: User) -> dict[str, list]:
    """Books other readers are allowed to see: reading and finished."""
    rows = list(
        Reading.objects.filter(
            user=user,
            status__in=[Reading.Status.READING, Reading.Status.FINISHED],
        ).order_by("-updated_at")
    )
    works = {work.id: work for work in works_queryset().filter(id__in=[row.work_id for row in rows])}
    shelves = {"reading": [], "finished": []}
    for row in rows:
        work = works.get(row.work_id)
        if work is None:
            continue
        key = "reading" if row.status == Reading.Status.READING else "finished"
        shelves[key].append(work)
    return shelves


def public_tracks(*, user: User) -> dict[str, list]:
    follows = (
        TrackFollow.objects.filter(
            user=user,
            state__in=[TrackFollow.State.FOLLOWING, TrackFollow.State.COMPLETED],
            track__owner__isnull=True,
        )
        .select_related("track")
        .order_by("track__position", "track__title")
    )
    own = Track.objects.filter(owner=user).order_by("-created_at")
    return {
        "following": [row.track for row in follows if row.state == TrackFollow.State.FOLLOWING],
        "completed": [row.track for row in follows if row.state == TrackFollow.State.COMPLETED],
        "own": list(own),
    }


def known_tracks(*, user: User) -> tuple[list[dict], int]:
    """Tracks they follow or finished, and any they've read at least three books of."""
    finished = set(
        Reading.objects.filter(user=user, status=Reading.Status.FINISHED).values_list("work_id", flat=True)
    )
    follows = {
        row.track_id: row.state
        for row in TrackFollow.objects.filter(
            user=user,
            state__in=[TrackFollow.State.FOLLOWING, TrackFollow.State.COMPLETED],
        )
    }
    tracks = Track.objects.filter(Q(pk__in=follows) | Q(owner__isnull=True, retired_at__isnull=True)).prefetch_related(
        Prefetch("stops", queryset=TrackStop.objects.order_by("position"))
    )
    rank = {TrackFollow.State.COMPLETED: 2, TrackFollow.State.FOLLOWING: 1}
    rows = []
    for track in tracks:
        if track.retired_at and track.id not in follows:
            continue
        work_ids = [stop.work_id for stop in track.stops.all()]
        total = len(work_ids)
        if total == 0:
            continue
        count = sum(1 for work_id in work_ids if work_id in finished)
        kept = follows.get(track.id)
        if kept is None and count < 3:
            continue
        rows.append(
            {
                "track": track,
                "kept": kept,
                "count": count,
                "total": total,
                "percent": 100 if kept == TrackFollow.State.COMPLETED else round(100 * count / total),
            }
        )
    rows.sort(key=lambda row: (rank.get(row["kept"], 0), row["count"] / row["total"]), reverse=True)
    finished_tracks = sum(
        1 for row in rows if row["kept"] == TrackFollow.State.COMPLETED or row["count"] == row["total"]
    )
    return rows[:6], finished_tracks


def public_reflections(*, user: User):
    return (
        Reflection.objects.filter(user=user, status=Reflection.Status.PUBLISHED)
        .select_related("work")
        .order_by("-written_on", "-created_at")
    )
