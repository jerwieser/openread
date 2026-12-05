from accounts.models import User
from bookshelf.models import Reading
from catalogue.selectors import works_queryset
from reflections.models import Reflection
from tracks.models import Track, TrackFollow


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


def public_reflections(*, user: User):
    return (
        Reflection.objects.filter(user=user, status=Reflection.Status.PUBLISHED)
        .select_related("work")
        .order_by("-written_on", "-created_at")
    )
