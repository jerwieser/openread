"""Goodreads and The StoryGraph CSV exports."""

import csv
import io
import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError

from bookshelf.models import Reading
from catalogue.models import Expression
from catalogue.selectors import edition_by_isbn

SOURCES = {
    "goodreads": {
        "name": "Goodreads",
        "site": "https://www.goodreads.com/review/import",
        "steps": [
            "On Goodreads, go to My Books, then Import and export.",
            "Click Export Library. Goodreads prepares the file, which can take a minute.",
            "Download goodreads_library_export.csv and choose it here.",
        ],
        "title": "title",
        "author": "author",
        "status": "exclusive shelf",
        "isbn": "isbn13",
        "first_author": False,
    },
    "storygraph": {
        "name": "The StoryGraph",
        "site": "https://app.thestorygraph.com/",
        "steps": [
            "On The StoryGraph, open the menu under your profile picture and go to Manage Account.",
            "Choose Export StoryGraph Library and generate the export, which can take a minute.",
            "Download the CSV file and choose it here.",
        ],
        "title": "title",
        "author": "authors",
        "status": "read status",
        "isbn": "isbn/uid",
        "first_author": True,
    },
}

SHELVES = {
    "read": Reading.Status.FINISHED,
    "currently-reading": Reading.Status.READING,
    "to-read": Reading.Status.WANT,
}


@dataclass(frozen=True)
class MatchedRow:
    title: str
    author: str
    status: str
    work: object | None


def status_for(shelf: str) -> str | None:
    shelf = shelf.strip().lower()
    if shelf in SHELVES:
        return SHELVES[shelf]
    if re.search(r"dnf|did-not-finish|not-finished|unfinished|abandon|gave-up", shelf):
        return Reading.Status.STOPPED
    if re.search(r"paus|on-hold", shelf):
        return Reading.Status.PAUSED
    return None


def parse_export(payload: str, source: str) -> list[MatchedRow]:
    """Read one site's export and match each row to a work, when we have it."""
    spec = SOURCES.get(source)
    if spec is None:
        raise ValidationError("Choose Goodreads or The StoryGraph.")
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
    missing = [spec[key] for key in ("title", "author", "status") if spec[key] not in fields]
    if missing:
        raise ValidationError(
            f"That doesn't look like an export from {spec['name']}. Choose the CSV file {spec['name']} gives you."
        )
    title_key = fields[spec["title"]]
    author_key = fields[spec["author"]]
    status_key = fields[spec["status"]]
    isbn_key = fields.get(spec["isbn"])

    rows: list[MatchedRow] = []
    for record in reader:
        if len(rows) >= 5000:
            break
        title = (record.get(title_key) or "").strip()
        if not title:
            continue
        status = status_for(record.get(status_key) or "")
        if status is None:
            continue
        author = (record.get(author_key) or "").strip()
        if spec["first_author"]:
            author = author.split(",")[0].strip()
        isbn = (record.get(isbn_key) or "").strip() if isbn_key else ""
        isbn = isbn.replace("=", "").replace('"', "")
        rows.append(MatchedRow(title=title, author=author, status=status, work=_match(title, isbn)))
    if not rows:
        raise ValidationError("No books with a known status were found in that file.")
    return rows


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
