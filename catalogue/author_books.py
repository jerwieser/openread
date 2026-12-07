"""List an author's books on Open Library, and save them to data/ for a later upload.

Finds the author by name (the best match, the others named as alternatives) or by their Open Library
key, then all their works, most editions first. Nothing is written to the database.

    uv run python -m catalogue.author_books "Jane Austen"
    uv run python -m catalogue.author_books OL21594A --save

Or: make author-books author="Jane Austen" save=1
"""

import argparse
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from catalogue.clients.openlibrary import BASE, SEARCH_FIELDS, Unavailable, get_json
from common.slugs import slugify

PAGE = 100
DATA = Path("data/openlibrary")
FORMAT = "openread-openlibrary-works/1"


def find_author(name_or_key: str) -> dict | None:
    """Return the Open Library author by key ("OL21594A") or the best match for a name."""
    if re.fullmatch(r"OL\d+A", name_or_key):
        record = get_json(f"{BASE}/authors/{name_or_key}.json")
        return {"key": name_or_key, "name": record.get("name", name_or_key), "others": []}
    docs = get_json(f"{BASE}/search/authors.json", {"q": name_or_key, "limit": 10}).get("docs", [])
    if not docs:
        return None
    docs.sort(key=lambda doc: doc.get("work_count", 0), reverse=True)
    best, *others = docs
    return {**best, "others": others}


def works_by(author_key: str) -> list[dict]:
    """Return every work of this author, most editions first."""
    works: list[dict] = []
    while True:
        params = {
            "q": f"author_key:{author_key}",
            "fields": f"{SEARCH_FIELDS},subject",
            "sort": "editions",
            "limit": PAGE,
            "offset": len(works),
        }
        page = get_json(f"{BASE}/search.json", params, timeout=30)
        docs = page.get("docs", [])
        works += docs
        if not docs or len(works) >= page.get("numFound", 0):
            return works
        time.sleep(0.3)


def ol_id(doc: dict) -> str:
    return doc["key"].removeprefix("/works/")


def with_wikidata(docs: list[dict]) -> list[dict]:
    """Attach each work's Wikidata item and the titles Wikidata knows, in a few batched queries."""
    from catalogue.clients import wikidata

    def run(text: str) -> list[dict]:
        return wikidata.query(text, timeout=60)

    print(f"Looking up {len(docs)} works on Wikidata…", file=sys.stderr)
    items = wikidata.items_of_ol_works([ol_id(doc) for doc in docs], run)
    known = wikidata.titles(sorted(set(items.values())), run) if items else {}
    print(f"{len(items)} of them are on Wikidata.", file=sys.stderr)
    return [
        {
            "ol_work": ol_id(doc),
            "record": doc,
            "wikidata": items.get(ol_id(doc)),
            "known": known.get(items[ol_id(doc)], {}) if ol_id(doc) in items else {},
        }
        for doc in docs
    ]


def save(author: dict, docs: list[dict]) -> Path:
    """Write the works to data/openlibrary/<author>-<key>.json and return its path."""
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / f"{slugify(author['name']) or 'author'}-{author['key']}.json"
    content = {
        "format": FORMAT,
        "saved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "author": {"key": author["key"], "name": author["name"]},
        "works": with_wikidata(docs),
    }
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("author", help='a name ("Jane Austen") or an Open Library key (OL21594A)')
    parser.add_argument("--save", action="store_true", help=f"also save them to {DATA}/")
    args = parser.parse_args(argv)

    try:
        author = find_author(args.author)
        if not author:
            print(f"No author on Open Library matches {args.author!r}.", file=sys.stderr)
            return 1
        docs = works_by(author["key"])
    except Unavailable as error:
        print(f"Open Library didn't answer: {error}", file=sys.stderr)
        return 1

    print(f"{author['name']} ({author['key']}): {len(docs)} works\n")
    for doc in docs:
        year = doc.get("first_publish_year") or "    "
        languages = ",".join(doc.get("language") or []) or "-"
        print(f"  {ol_id(doc):<12} {year}  {doc.get('edition_count', 0):>3} ed.  {languages:<8}  {doc.get('title')}")
    for other in author["others"]:
        print(f"\nAlso matching: {other.get('name')} ({other['key']}), {other.get('work_count', 0)} works", end="")
    if author["others"]:
        print("\nPass a key instead of the name to list one of those.")

    if not args.save:
        print("\nNot saved. Add --save (with make: save=1) to write them to data/openlibrary/.")
        return 0
    print(file=sys.stderr)
    try:
        path = save(author, [doc for doc in docs if doc.get("title")])
    except Unavailable as error:
        print(f"Not saved: Wikidata didn't answer ({error}). Try again in a moment.", file=sys.stderr)
        return 1
    print(f"\nSaved to {path}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
