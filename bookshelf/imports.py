"""Goodreads and The StoryGraph CSV exports."""

import csv
import io
import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError

from bookshelf.models import Reading
from catalogue.models import Expression
from catalogue.selectors import edition_by_isbn

GOODREADS = {
    "read": Reading.Status.FINISHED,
    "currently-reading": Reading.Status.READING,
    "to-read": Reading.Status.WANT,
}
STORYGRAPH = {
    **GOODREADS,
    "paused": Reading.Status.PAUSED,
    "did-not-finish": Reading.Status.STOPPED,
    "dnf": Reading.Status.STOPPED,
}


@dataclass(frozen=True)
class MatchedRow:
    title: str
    author: str
    status: str
    work: object | None


def parse_export(payload: str) -> list[MatchedRow]:
    """Read an export and match each row to a work, when we have it."""
    if len(payload) > 2_000_000:
        raise ValidationError("That file is too large.")
    sample = payload[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(payload), dialect=dialect)
    if not reader.fieldnames:
        raise ValidationError("That file has no header row.")
    fields = {name.strip().lower(): name for name in reader.fieldnames if name}
    title_key = _field(fields, "title")
    if title_key is None:
        raise ValidationError("The file needs a Title column.")
    author_key = _field(fields, "author", "authors")
    isbn_key = _field(fields, "isbn13", "isbn", "isbn/uid")
    status_key = _field(fields, "exclusive shelf", "read status", "status")
    if status_key is None:
        raise ValidationError("The file needs a shelf or read-status column.")
    mapping = STORYGRAPH if "read status" in fields else GOODREADS

    rows: list[MatchedRow] = []
    for record in reader:
        if len(rows) >= 5000:
            break
        title = (record.get(title_key) or "").strip()
        if not title:
            continue
        raw_status = (record.get(status_key) or "").strip().lower()
        status = mapping.get(raw_status)
        if status is None:
            continue
        author = (record.get(author_key) or "").strip() if author_key else ""
        isbn = (record.get(isbn_key) or "").strip() if isbn_key else ""
        rows.append(MatchedRow(title=title, author=author, status=status, work=_match(title, isbn)))
    if not rows:
        raise ValidationError("No books with a known status were found in that file.")
    return rows


def _field(fields: dict[str, str], *names: str) -> str | None:
    for name in names:
        if name in fields:
            return fields[name]
    return None


def _match(title: str, isbn: str):
    digits = re.sub(r"[^0-9Xx]", "", isbn)
    if len(digits) == 10:
        digits = _isbn13(digits)
    if len(digits) == 13:
        edition = edition_by_isbn(digits)
        if edition is not None:
            return edition.expression.work
    expression = Expression.objects.select_related("work").filter(title__iexact=title).order_by("-is_original").first()
    return expression.work if expression is not None else None


def _isbn13(isbn10: str) -> str:
    core = "978" + isbn10[:9]
    total = sum((1 if index % 2 == 0 else 3) * int(digit) for index, digit in enumerate(core))
    check = (10 - (total % 10)) % 10
    return core + str(check)
