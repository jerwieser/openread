"""Add works saved by `make author-books save=1` (data/openlibrary/*.json).

A work already stored under that Open Library id is left as it is. The same book under another id
(same Wikidata item, or the same title and author) is not inserted again: the extra id is remembered
on the work we have. Running the upload a second time changes nothing.
"""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from catalogue.models import Edition, Work, WorkAuthor
from catalogue.services import author_get_or_create, expression_add, work_create
from common.languages import LANGUAGE_CODE

FORMAT = "openread-openlibrary-works/1"
COVERS = "https://covers.openlibrary.org/b/id"
SAME_TITLE = 0.6
ARTICLE = re.compile(r"^(the|a|an|de|het|een|le|la|les|l'|der|die|das|ein|eine|el|los|las|un|una|il|lo|gli|o|os|as)\s+")


def fold(value: str) -> str:
    """Remove case and accents: "Misérables" becomes "miserables"."""
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))


def main_title(title: str) -> str:
    """A title without case, accents, a subtitle, or a leading article."""
    return ARTICLE.sub("", re.sub(r"\s*[:;(/].*$", "", fold(title))).strip()


def _trigrams(value: str) -> set[str]:
    return {f"  {word} "[i : i + 3] for word in re.findall(r"\w+", value) for i in range(len(word) + 1)}


def similarity(left: str, right: str) -> float:
    one, two = _trigrams(left), _trigrams(right)
    return len(one & two) / len(one | two) if one | two else 0.0


def read_file(path: Path) -> dict:
    content = json.loads(path.read_text(encoding="utf-8"))
    if content.get("format") != FORMAT:
        raise ValueError(f"{path} is not a file from author-books --save ({FORMAT}).")
    return content


def _names(entry: dict) -> tuple[list[str], list[str]]:
    record = entry.get("record") or {}
    known = entry.get("known") or {}
    titles = [record.get("title") or "", *list((known.get("titles") or {}).values())]
    authors = [
        *(name for _item, name in known.get("authors") or []),
        *(record.get("author_name") or []),
    ]
    titles = [title.strip() for title in titles if title and str(title).strip()]
    authors = [name.strip() for name in authors if name and str(name).strip()]
    # keep the first spelling of each
    seen: set[str] = set()
    unique_authors = []
    for name in authors:
        key = fold(name)
        if key not in seen:
            seen.add(key)
            unique_authors.append(name[:200])
    return titles, unique_authors[:10]


@dataclass
class Index:
    by_ol: dict[str, Work] = field(default_factory=dict)
    by_wiki: dict[str, Work] = field(default_factory=dict)
    by_surname: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    works: dict[int, Work] = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Index":
        index = cls()
        for work in Work.objects.prefetch_related("expressions", "work_authors__author"):
            index._remember(work)
        return index

    def _remember(self, work: Work) -> None:
        self.works[work.pk] = work
        if work.ol_work:
            self.by_ol[work.ol_work] = work
        for other in work.other_ol_works or []:
            self.by_ol[other] = work
        if work.wikidata:
            self.by_wiki[work.wikidata] = work
        titles = [main_title(row.title) for row in work.expressions.all() if row.title]
        surnames = {fold(link.author.name.split()[-1]) for link in work.work_authors.all() if link.author.name.split()}
        for surname in surnames:
            for title in titles:
                if title:
                    self.by_surname.setdefault(surname, []).append((title, work.pk))

    def match(self, qid: str | None, titles: list[str], authors: list[str]) -> Work | None:
        if qid and qid in self.by_wiki:
            return self.by_wiki[qid]
        wanted = [main_title(title) for title in titles if main_title(title)]
        surnames = {fold(name.split()[-1]) for name in authors if name.split()}
        best: tuple[float, int] | None = None
        for surname in surnames:
            for title, work_id in self.by_surname.get(surname, []):
                score = max((similarity(title, wanted_title) for wanted_title in wanted), default=0)
                if best is None or score > best[0]:
                    best = (score, work_id)
        if best and best[0] >= SAME_TITLE:
            return self.works[best[1]]
        return None

    def _stage(self, ol_id: str, qid: str | None, titles: list[str], authors: list[str]) -> None:
        """Remember a book that a dry run would add, so a later duplicate in the file is seen."""
        placeholder = Work(ol_work=ol_id, wikidata=qid)
        key = id(placeholder)
        self.works[key] = placeholder
        self.by_ol[ol_id] = placeholder
        if qid:
            self.by_wiki.setdefault(qid, placeholder)
        surnames = {fold(name.split()[-1]) for name in authors if name.split()}
        for surname in surnames:
            for title in titles:
                folded = main_title(title)
                if folded:
                    self.by_surname.setdefault(surname, []).append((folded, key))


def _language(known: dict, record: dict) -> str:
    code = (known.get("language") or "").strip().lower()
    if LANGUAGE_CODE.fullmatch(code):
        return code
    codes = {str(item).strip().lower() for item in record.get("language") or []}
    if len(codes) == 1 and LANGUAGE_CODE.fullmatch(next(iter(codes))):
        return next(iter(codes))
    return "en"


def _link(work: Work, ol_id: str, qid: str | None, index: Index) -> None:
    changed = []
    if not work.ol_work:
        work.ol_work = ol_id
        changed.append("ol_work")
    elif ol_id != work.ol_work and ol_id not in (work.other_ol_works or []):
        work.other_ol_works = [*work.other_ol_works, ol_id]
        changed.append("other_ol_works")
    if qid and not work.wikidata and index.by_wiki.get(qid) in {None, work}:
        work.wikidata = qid
        changed.append("wikidata")
    if changed and work.pk:
        work.save(update_fields=[*changed, "updated_at"])


def _create(entry: dict, titles: list[str], authors: list[str]) -> Work:
    record = entry["record"]
    known = entry.get("known") or {}
    qid = entry.get("wikidata") or None
    language = _language(known, record)
    titled = known.get("titles") or {}
    title = (titled.get(language) or record.get("title") or titles[0]).strip()
    year = record.get("first_publish_year")
    year = year if isinstance(year, int) else None
    work = work_create(
        title=title,
        author_name=authors[0] if authors else "Unknown author",
        year=year,
        language=language,
        source=Work.Source.OPENLIBRARY,
        ol_work=entry["ol_work"],
        categories=[],
    )
    if qid and not Work.objects.filter(wikidata=qid).exists():
        work.wikidata = qid
    work.identified_at = timezone.now()
    work.save(update_fields=["wikidata", "identified_at", "updated_at"])
    for position, name in enumerate(authors[1:], start=1):
        WorkAuthor.objects.get_or_create(
            work=work,
            author=author_get_or_create(name=name),
            defaults={"position": position},
        )
    for code, translated in titled.items():
        code = str(code).strip().lower()
        if code != language and LANGUAGE_CODE.fullmatch(code) and translated:
            expression_add(work=work, language=code, title=str(translated)[:500])
    cover_id = record.get("cover_i")
    if cover_id:
        original = work.expressions.filter(is_original=True).first() or work.expressions.first()
        if original is not None:
            Edition.objects.create(expression=original, cover_source=f"{COVERS}/{cover_id}-L.jpg")
    return work


def upload(entries: list[dict], *, dry_run: bool = False) -> dict[str, int]:
    """Add entries from one saved file. Returns how many were added, already stored, or duplicates."""
    index = Index.load()
    counts = {"added": 0, "had": 0, "duplicate": 0}
    for entry in entries:
        ol_id = entry.get("ol_work") or ""
        record = entry.get("record") or {}
        if not ol_id or not record.get("title"):
            continue
        if ol_id in index.by_ol:
            counts["had"] += 1
            continue
        titles, authors = _names(entry)
        qid = entry.get("wikidata") or None
        existing = index.match(qid, titles, authors)
        with transaction.atomic():
            if existing is not None and existing.pk:
                if not dry_run:
                    _link(existing, ol_id, qid, index)
                counts["duplicate"] += 1
                work = existing
            elif existing is not None:
                counts["duplicate"] += 1
                work = existing
            else:
                work = None if dry_run else _create(entry, titles, authors)
                counts["added"] += 1
            if dry_run:
                transaction.set_rollback(True)
        if work is not None and work.pk and existing is None:
            index._remember(work)
        elif work is not None and work.pk:
            index.by_ol[ol_id] = work
            if qid and qid not in index.by_wiki:
                index.by_wiki[qid] = work
        else:
            index._stage(ol_id, qid, titles, authors)
    return counts
