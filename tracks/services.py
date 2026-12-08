from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from bookshelf.models import Reading
from catalogue.models import Work
from common.slugs import unique_slug
from tracks.models import Track, TrackFollow, TrackSkip, TrackStop
from tracks.selectors import ordered_works


@transaction.atomic
def track_create(*, owner, title: str, description: str, works: list[Work]) -> Track:
    track = Track.objects.create(
        owner=owner,
        slug=unique_slug(Track, title),
        title=title.strip(),
        description=description.strip(),
    )
    _replace_stops(track=track, works=works)
    return track


@transaction.atomic
def track_update(
    *, user, track: Track, title: str, description: str, works: list[Work], backdrop: str, image=None
) -> Track:
    _owned(user, track)
    track.title = title.strip()
    track.description = description.strip()
    track.backdrop = backdrop
    fields = ["title", "description", "backdrop", "updated_at"]
    if image is not None:
        track.image.save(_picture_name(track, image), image, save=False)
        fields.append("image")
    track.save(update_fields=fields)
    _replace_stops(track=track, works=works)
    TrackSkip.objects.filter(track=track).exclude(work__in=works).delete()
    for follow in TrackFollow.objects.filter(track=track, state=TrackFollow.State.FOLLOWING):
        advance_track(user=follow.user, track=track)
    return track


@transaction.atomic
def track_delete(*, user, track: Track) -> None:
    _owned(user, track)
    track.delete()


def _picture_name(track: Track, upload) -> str:
    name = (getattr(upload, "name", "") or "").lower()
    if name.endswith(".png"):
        ext = "png"
    elif name.endswith(".webp"):
        ext = "webp"
    elif name.endswith(".gif"):
        ext = "gif"
    else:
        ext = "jpg"
    return f"{track.slug}.{ext}"


def _owned(user, track: Track) -> None:
    if track.owner_id != user.id:
        raise PermissionDenied("Only the reader who made this track can change it.")


def _replace_stops(*, track: Track, works: list[Work]) -> None:
    if len(works) > 100:
        raise ValidationError("A track can hold at most 100 books.")
    seen: set[int] = set()
    ordered: list[Work] = []
    for work in works:
        if work.id in seen:
            continue
        seen.add(work.id)
        ordered.append(work)
    track.stops.all().delete()
    TrackStop.objects.bulk_create(
        [TrackStop(track=track, position=position, work=work) for position, work in enumerate(ordered, start=1)]
    )


@transaction.atomic
def follow_set(*, user, track: Track, state: str | None) -> TrackFollow | None:
    if state is None:
        TrackFollow.objects.filter(user=user, track=track).delete()
        return None
    if state not in TrackFollow.State.values:
        raise ValidationError("Choose what to do with this track.")
    now = timezone.now()
    follow, _created = TrackFollow.objects.get_or_create(
        user=user,
        track=track,
        defaults={"state": state},
    )
    follow.state = state
    if state == TrackFollow.State.FOLLOWING and follow.started_at is None:
        follow.started_at = now
    if state == TrackFollow.State.PAUSED:
        follow.paused_at = now
    if state == TrackFollow.State.COMPLETED:
        follow.completed_at = now
    follow.save()
    if state == TrackFollow.State.FOLLOWING:
        advance_track(user=user, track=track)
    return follow


@transaction.atomic
def skip_set(*, user, track: Track, work: Work, reason: str | None) -> None:
    if work.id not in set(track.stops.values_list("work_id", flat=True)):
        raise ValidationError("That book is not on this track.")
    if reason is None:
        TrackSkip.objects.filter(user=user, track=track, work=work).delete()
    else:
        if reason not in TrackSkip.Reason.values:
            raise ValidationError("Choose a reason.")
        TrackSkip.objects.update_or_create(
            user=user,
            track=track,
            work=work,
            defaults={"reason": reason},
        )
    follow = TrackFollow.objects.filter(user=user, track=track).first()
    if follow is not None and follow.state == TrackFollow.State.FOLLOWING:
        advance_track(user=user, track=track)


@transaction.atomic
def advance_track(*, user, track: Track) -> None:
    """Complete a followed track whose stops are all done, or queue the next book."""
    follow = TrackFollow.objects.filter(user=user, track=track, state=TrackFollow.State.FOLLOWING).first()
    if follow is None:
        return
    works = ordered_works(track)
    if not works:
        return
    skipped = set(TrackSkip.objects.filter(user=user, track=track).values_list("work_id", flat=True))
    finished = set(
        Reading.objects.filter(user=user, status=Reading.Status.FINISHED, work__in=works).values_list(
            "work_id", flat=True
        )
    )
    nxt = next((work for work in works if work.id not in finished and work.id not in skipped), None)
    if nxt is None:
        follow.state = TrackFollow.State.COMPLETED
        follow.completed_at = timezone.now()
        follow.save(update_fields=["state", "completed_at", "updated_at"])
        return
    if not Reading.objects.filter(user=user, work=nxt).exists():
        Reading.objects.create(user=user, work=nxt, status=Reading.Status.WANT)


def advance_tracks_containing(*, user, work: Work) -> None:
    track_ids = TrackFollow.objects.filter(
        user=user,
        state=TrackFollow.State.FOLLOWING,
        track__stops__work=work,
    ).values_list("track_id", flat=True)
    for track in Track.objects.filter(id__in=track_ids):
        advance_track(user=user, track=track)
