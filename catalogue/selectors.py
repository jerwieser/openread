"""Read the catalogue. Presentation for templates lives here, not in the models."""

from dataclasses import dataclass

from django.db import connection
from django.db.models import Exists, OuterRef, Prefetch, Q

from catalogue.models import Author, Edition, Expression, Work, WorkAuthor
from common.languages import language_name
from common.slugs import escape_like


@dataclass(frozen=True)
class EditionView:
    publisher: str
    year: int | None
    isbn: str


@dataclass(frozen=True)
class ExpressionView:
    language: str
    language_name: str
    title: str
    original: bool
    year: int | None
    editions: tuple[EditionView, ...]


@dataclass(frozen=True)
class BookCard:
    work: Work
    slug: str
    title: str
    authors: str
    author_links: tuple[tuple[str, str], ...]
    year: int | None
    approximate: bool
    cover: str | None
    language: str | None
    language_name: str
    categories: tuple[str, ...]
    difficulty: str
    curated: bool
    url: str
    expressions: tuple[ExpressionView, ...]


def works_queryset():
    authors = WorkAuthor.objects.select_related("author").prefetch_related("author__names").order_by("position")
    return Work.objects.prefetch_related(
        Prefetch("work_authors", queryset=authors),
        Prefetch(
            "expressions", queryset=Expression.objects.prefetch_related("editions").order_by("-is_original", "language")
        ),
    )


def _author_label(author: Author, languages: list[str]) -> str:
    by_language = {row.language: row.name for row in author.names.all()}
    for language in languages:
        if language in by_language:
            return by_language[language]
    return author.name


def _cover(work: Work) -> str | None:
    source = ""
    for expression in work.expressions.all():
        for edition in expression.editions.all():
            if edition.cover:
                return edition.cover.url
            if edition.cover_source and not source:
                source = edition.cover_source
    return source or None


def _title(work: Work, languages: list[str]) -> tuple[str, str | None]:
    expressions = list(work.expressions.all())
    by_language = {row.language: row for row in expressions if row.title}
    for language in languages:
        row = by_language.get(language)
        if row is not None:
            return row.title, row.language
    original = next((row for row in expressions if row.is_original and row.title), None)
    if original is not None:
        return original.title, original.language
    titled = next((row for row in expressions if row.title), None)
    if titled is not None:
        return titled.title, titled.language
    return work.slug, None


def present_work(work: Work, *, languages: list[str]) -> BookCard:
    title, language = _title(work, languages)
    links = tuple((row.author.slug, _author_label(row.author, languages)) for row in work.work_authors.all())
    expressions = []
    for row in work.expressions.all():
        editions = tuple(
            EditionView(publisher=edition.publisher, year=edition.year, isbn=edition.isbn or "")
            for edition in row.editions.all()
            if edition.isbn or edition.publisher or edition.year or edition.ol_edition
        )
        expressions.append(
            ExpressionView(
                language=row.language,
                language_name=language_name(row.language),
                title=row.title,
                original=row.is_original,
                year=row.year,
                editions=editions,
            )
        )
    return BookCard(
        work=work,
        slug=work.slug,
        title=title,
        authors=", ".join(name for _slug, name in links) or "Unknown author",
        author_links=links,
        year=work.year,
        approximate=work.is_year_approximate,
        cover=_cover(work),
        language=language,
        language_name=language_name(language) if language else "",
        categories=tuple(work.categories),
        difficulty=work.get_difficulty_display() or "",
        curated=work.is_curated,
        url=work.url,
        expressions=tuple(expressions),
    )


def present_works(*, works, languages: list[str]) -> list[BookCard]:
    return [present_work(work, languages=languages) for work in works]


def for_languages(queryset, languages: list[str] | None):
    """Works that have a title in one of these languages. None leaves the list unfiltered."""
    if not languages:
        return queryset
    return queryset.filter(expressions__language__in=languages).distinct()


def with_covers(queryset):
    """Works that have a picture: a file we keep, or a source URL."""
    return queryset.filter(
        Q(expressions__editions__cover__gt="") | Q(expressions__editions__cover_source__gt="")
    ).distinct()


def with_editions(queryset):
    """Works with a publication. A row that only holds the cover does not count."""
    editions = Edition.objects.filter(expression__work_id=OuterRef("pk")).filter(
        Q(isbn__gt="") | Q(publisher__gt="") | Q(ol_edition__gt="") | Q(year__isnull=False)
    )
    return queryset.filter(Exists(editions))


def search_works(
    *,
    query: str,
    category: str = "",
    limit: int | None = 24,
    offset: int = 0,
    languages: list[str] | None = None,
    covers: bool = False,
):
    """Title or author, in any language. A match at the start ranks first."""
    words = query.strip()
    if not words:
        return works_queryset().none()
    escaped = escape_like(words)
    language_sql = ""
    cover_sql = ""
    category_sql = ""
    params: dict = {"start": f"{escaped}%", "within": f"%{escaped}%"}
    limit_sql = ""
    if limit is not None:
        params["limit"] = limit
        params["offset"] = offset
        limit_sql = "LIMIT %(limit)s OFFSET %(offset)s"
    if category:
        category_sql = "AND work_id IN (SELECT id FROM works WHERE %(category)s = ANY(categories))"
        params["category"] = category
    if covers:
        cover_sql = """
            AND work_id IN (
                SELECT expression.work_id
                FROM expressions expression
                JOIN editions edition ON edition.expression_id = expression.id
                WHERE edition.cover <> '' OR edition.cover_source <> ''
            )
            AND work_id IN (
                SELECT expression.work_id
                FROM expressions expression
                JOIN editions edition ON edition.expression_id = expression.id
                WHERE edition.isbn <> ''
                   OR edition.publisher <> ''
                   OR edition.ol_edition <> ''
                   OR edition.year IS NOT NULL
            )
        """
    if languages:
        language_sql = """
            AND work_id IN (
                SELECT expression.work_id FROM expressions expression WHERE expression.language = ANY(%(languages)s)
            )
        """
        params["languages"] = languages
    sql = f"""
        WITH found AS (
            SELECT expression.work_id, expression.title AS words
            FROM expressions expression
            WHERE expression.title ILIKE %(within)s ESCAPE '\\'
            UNION ALL
            SELECT link.work_id, author.name
            FROM authors author
            JOIN work_authors link ON link.author_id = author.id
            WHERE author.name ILIKE %(within)s ESCAPE '\\'
            UNION ALL
            SELECT link.work_id, translated.name
            FROM author_names translated
            JOIN work_authors link ON link.author_id = translated.author_id
            WHERE translated.name ILIKE %(within)s ESCAPE '\\'
        )
        SELECT work_id
        FROM found
        WHERE TRUE
        {language_sql}
        {cover_sql}
        {category_sql}
        GROUP BY work_id
        ORDER BY max(CASE WHEN words ILIKE %(start)s ESCAPE '\\' THEN 2 ELSE 1 END) DESC, work_id
        {limit_sql}
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        ids = [row[0] for row in cursor.fetchall()]
    if not ids:
        return []
    found = {work.id: work for work in works_queryset().filter(id__in=ids)}
    return [found[work_id] for work_id in ids if work_id in found]


def categories() -> list[str]:
    seen: set[str] = set()
    for row in Work.objects.exclude(categories=[]).values_list("categories", flat=True):
        seen.update(row)
    return sorted(seen)


def books_for_discover(*, category: str = "", limit: int = 24, offset: int = 0, languages: list[str] | None = None):
    queryset = works_queryset().order_by("-is_curated", "slug")
    if category:
        queryset = queryset.filter(categories__contains=[category])
    queryset = with_editions(with_covers(for_languages(queryset, languages)))
    return queryset[offset : offset + limit]


def author_books(*, author: Author, languages: list[str] | None = None):
    found = for_languages(works_queryset().filter(authors=author), languages)
    return with_editions(with_covers(found)).order_by("year", "slug")


def edition_by_isbn(isbn: str) -> Edition | None:
    return Edition.objects.select_related("expression__work").filter(isbn=isbn).first()
