from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db import connection
from django.db.models import Count, Exists, Func, Max, Min, OuterRef, Prefetch, Q, TextField, Value

from catalogue.models import Author, Edition, Expression, Work
from catalogue.selectors import search_tsquery, works_for_cards
from tracks.models import Track, TrackFollow, TrackSkip, TrackStop


def public_tracks():
    return Track.objects.filter(owner__isnull=True, retired_at__isnull=True).order_by("position", "title")


def _stops_with_covers():
    """Stops in reading order, with only the editions a cover can come from.

    The shelf looks for a stored cover, then a cover URL. The rest of the
    edition rows are the Open Library catalogue and are not needed here.
    """
    covers = Edition.objects.filter(Q(cover__gt="") | Q(cover_source__gt=""))
    expressions = Expression.objects.filter(Exists(covers.filter(expression_id=OuterRef("pk")))).prefetch_related(
        Prefetch("editions", queryset=covers)
    )
    return (
        TrackStop.objects.select_related("work")
        .prefetch_related(Prefetch("work__expressions", queryset=expressions))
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
    found = {work.id: work for work in works_for_cards().filter(id__in=ids)}
    return [found[work_id] for work_id in ids if work_id in found]


def progress_summary(*, user, tracks) -> dict[int, tuple[int, int, int | None]]:
    """Done, total, and the next work id for each track. The books themselves stay unloaded."""
    from bookshelf.models import Reading

    track_ids = [track.id for track in tracks]
    if not track_ids:
        return {}
    by_track: dict[int, list[int]] = {track_id: [] for track_id in track_ids}
    work_ids: set[int] = set()
    stops = (
        TrackStop.objects.filter(track_id__in=track_ids)
        .order_by("track_id", "position")
        .values_list("track_id", "work_id")
    )
    for track_id, work_id in stops:
        by_track[track_id].append(work_id)
        work_ids.add(work_id)
    skipped = set(TrackSkip.objects.filter(user=user, track_id__in=track_ids).values_list("track_id", "work_id"))
    finished: set[int] = set()
    if work_ids:
        finished = set(
            Reading.objects.filter(
                user=user,
                work_id__in=work_ids,
                status=Reading.Status.FINISHED,
            ).values_list("work_id", flat=True)
        )
    summary = {}
    for track_id, ids in by_track.items():
        done = 0
        nxt = None
        for work_id in ids:
            if work_id in finished or (track_id, work_id) in skipped:
                done += 1
            elif nxt is None:
                nxt = work_id
        summary[track_id] = (done, len(ids), nxt)
    return summary


def progress_for(*, user, track: Track) -> tuple[int, int, Work | None]:
    """How many stops are done, how many there are, and the next one."""
    done, total, nxt_id = progress_summary(user=user, tracks=[track]).get(track.id, (0, 0, None))
    nxt = Work.objects.filter(pk=nxt_id).only("id", "slug").first() if nxt_id else None
    return done, total, nxt


def follow_for(*, user, track: Track) -> TrackFollow | None:
    if not user.is_authenticated:
        return None
    return TrackFollow.objects.filter(user=user, track=track).first()


def skipped_ids(*, user, track: Track) -> set[int]:
    if not user.is_authenticated:
        return set()
    return set(TrackSkip.objects.filter(user=user, track=track).values_list("work_id", flat=True))


class _ArrayToString(Func):
    """array_to_string so a search word can match inside a tag."""

    function = "array_to_string"
    output_field = TextField()


def _track_word(word: str) -> Q:
    clauses = [
        Q(title__icontains=word),
        Q(tagline__icontains=word),
        Q(description__icontains=word),
        Q(_tag_text__icontains=word),
    ]
    tsq = search_tsquery(word)
    if tsq:
        # Titles and author names are the large tables. The track's own text is not.
        query = SearchQuery(tsq, config="simple", search_type="raw")
        title = Expression.objects.annotate(search=SearchVector("title", config="simple")).filter(
            search=query, work__stops__track_id=OuterRef("pk")
        )
        author = Author.objects.annotate(search=SearchVector("name", config="simple")).filter(
            search=query, works__stops__track_id=OuterRef("pk")
        )
        clauses.extend((Q(Exists(title)), Q(Exists(author))))
    return Q(*clauses, _connector=Q.OR)


def matching_tracks(*, tags: list[str], words: list[str]):
    """Public tracks that have every chosen tag, and every word in the search."""
    found = public_tracks()
    for tag in tags:
        found = found.filter(tags__contains=[tag])
    words = [word for word in words if word]
    if not words:
        return found
    found = found.annotate(_tag_text=_ArrayToString("tags", Value(" ")))
    for word in words:
        found = found.filter(_track_word(word))
    return found


def public_tag_counts(selected: list[str]) -> list[tuple[str, int]]:
    """Tags still on the public tracks the chosen tags leave, most used first."""
    clauses = ["owner_id IS NULL", "retired_at IS NULL"]
    params: list = []
    for tag in selected:
        clauses.append("tags @> %s::varchar[]")
        params.append([tag])
    exclude = ""
    if selected:
        exclude = "WHERE tag <> ALL(%s::varchar[])"
        params.append(selected)
    sql = f"""
        SELECT tag, count(*)::int
        FROM (
            SELECT unnest(tags) AS tag
            FROM tracks
            WHERE {" AND ".join(clauses)}
        ) offered
        {exclude}
        GROUP BY tag
        ORDER BY count(*) DESC, lower(tag)
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return [(row[0], row[1]) for row in cursor.fetchall()]
